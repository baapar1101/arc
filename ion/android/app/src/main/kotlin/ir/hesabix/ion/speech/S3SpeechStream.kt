package ir.hesabix.ion.speech

import okhttp3.Call
import okhttp3.Callback
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.Response
import android.net.ConnectivityManager
import android.net.Network
import android.util.Log
import okio.BufferedSink
import java.io.IOException
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/** What a request says about the dictation, beyond its audio. */
data class S3Request(
    /** BCP-47 tag of the main spoken language. */
    val language: String = "en-US",
    /** Other languages the speaker mixes in, sent as Gboard sends its other keyboard languages. */
    val extraLanguages: List<String> = emptyList(),
    /** Package of the app being typed into; Gboard omits the field when it has none. */
    val triggerApp: String? = null,
    val maskOffensiveWords: Boolean = false,
)

/** One server session's audio sink, as [DictationSession] drives it. */
interface Recognizer {
    fun start()
    /** Queues Ogg bytes of any length. */
    fun feed(chunk: ByteArray)
    /** Ends the audio; the result follows. */
    fun finish()
    /** Drops the session; no result follows. */
    fun cancel()
}

/**
 * Client for Gboard's Rambler dictation backend: gRPC bidi streaming to
 * speech.s3.S3StubbyClientConnectorService/S3Bidi with hand-encoded protobuf.
 * Field numbers reverse-engineered from Gboard 18.5.3 (aatd/aasw/aasv/aatf/aatb/aawg/aatk).
 */
class S3SpeechStream(
    private val request: S3Request,
    private val onDone: (Result<String>) -> Unit,
    private val onText: ((text: String, isFinal: Boolean) -> Unit)? = null,
    client: OkHttpClient = S3.client,
) : Recognizer {
    private val http = client
    /** Encoded Ogg Opus bytes; the empty array marks the end of audio. */
    private val queue = LinkedBlockingQueue<ByteArray>()
    private var call: Call? = null
    @Volatile private var finished = false
    /** The end of data went out: a final result now is the last. */
    @Volatile private var ended = false
    private val committed = StringBuilder()
    private var lastPartial = ""

    override fun feed(chunk: ByteArray) {
        if (chunk.isNotEmpty()) queue.put(chunk)
    }

    override fun finish() {
        queue.put(END)
    }

    override fun cancel() {
        finished = true
        queue.clear()
        queue.put(END)
        call?.cancel()
    }

    // ---- streaming ----

    override fun start() {
        val t0 = System.nanoTime()
        fun elapsedMs() = (System.nanoTime() - t0) / 1_000_000
        // Duplex: the response is read while the audio still goes out, so a server that refuses
        // the session says so at once, not after the last word.
        val body = object : RequestBody() {
            override fun contentType() = GRPC_TYPE
            override fun isOneShot() = true
            override fun isDuplex() = true

            // Gboard writes this RPC on Cronet BidirectionalStream so HEADERS/DATA and the
            // response run together. OkHttp only starts reading the response after writeTo
            // returns, so the writer has to own the sink on another thread; closing it ends
            // the request half, like Cronet's endOfStream.
            override fun writeTo(sink: BufferedSink) {
                Thread({ write(sink, ::elapsedMs) }, "S3Stream writer").start()
            }
        }
        val req = Request.Builder()
            .url(GoogleSpeechIdentity.URL)
            .header("te", "trailers")
            .header("user-agent", GoogleSpeechIdentity.GRPC_USER_AGENT)
            .header("x-goog-api-key", GoogleSpeechIdentity.API_KEY)
            .header("x-android-package", GoogleSpeechIdentity.PACKAGE)
            .header("x-android-cert", GoogleSpeechIdentity.CERT)
            .post(body)
            .build()
        call = http.newCall(req)
        call?.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                complete(Result.failure(e))
            }

            override fun onResponse(call: Call, response: Response) {
                response.use { resp ->
                    val earlyStatus = resp.header("grpc-status")
                    if (!resp.isSuccessful || (earlyStatus != null && earlyStatus != "0")) {
                        // A trailers-only error carries its gRPC status in the headers; a proxy
                        // error has only the HTTP one.
                        val code = earlyStatus?.toIntOrNull() ?: grpcStatusOf(resp.code)
                        complete(Result.failure(
                            S3Exception(code, resp.header("grpc-message") ?: resp.message)))
                        return
                    }
                    readResponses(resp)
                }
            }
        })
    }

    /** The header, the audio as it is fed and the end, each batch flushed to the network at once. */
    private fun write(sink: BufferedSink, elapsedMs: () -> Long) {
        try {
            sink.use { out ->
                out.write(grpcFrame(s3Header(request, elapsedMs())))
                out.flush()
                val chunks = Chunker(GoogleSpeechIdentity.CHUNK)
                while (!finished) {
                    val bytes = queue.poll(120, TimeUnit.SECONDS)
                        ?: throw IOException("no audio within 120 s")
                    val end = bytes === END
                    for (c in if (end) chunks.drain() else chunks.add(bytes)) {
                        out.write(grpcFrame(s3Audio(c, elapsedMs())))
                    }
                    if (end) {
                        ended = true
                        if (!finished) out.write(grpcFrame(S3_END))
                        out.flush()
                        break
                    }
                    out.flush()
                }
            }
        } catch (e: IOException) {
            // A session already answered or cancelled stops writing; otherwise the response side
            // reports the failure once the call is gone.
            if (!finished) {
                android.util.Log.w("S3Stream", "audio upload failed", e)
                call?.cancel()
            }
        }
    }

    private fun readResponses(resp: Response) {
        val src = resp.body?.byteStream()
            ?: run { complete(Result.failure(S3Exception(-1, "empty body"))); return }
        var messages = 0
        try {
            while (true) {
                val lenBuf = ByteArray(5)
                if (readFully(src, lenBuf) < 5) break
                if (lenBuf[0].toInt() != 0) throw S3Exception(-1, "compressed frame")
                val len = (lenBuf[1].toInt() and 0xFF shl 24) or
                    (lenBuf[2].toInt() and 0xFF shl 16) or
                    (lenBuf[3].toInt() and 0xFF shl 8) or
                    (lenBuf[4].toInt() and 0xFF)
                if (len > 4_000_000) throw S3Exception(-1, "oversized frame $len")
                val payload = ByteArray(len)
                if (readFully(src, payload) < len) break
                handleMessage(payload)
            }
            val trailers = resp.trailers()
            val status = trailers["grpc-status"] ?: "0"
            if (status != "0") {
                complete(Result.failure(S3Exception(status.toInt(),
                    trailers["grpc-message"] ?: "trailer failure")))
                return
            }
            // A clean end with no transcript (silence) is an empty result, not a failure.
            complete(Result.success(joinedText()))
        } catch (e: Exception) {
            complete(Result.failure(e))
        }
    }

    // ---- response decoding ----

    private fun handleMessage(payload: ByteArray) {
        when (val update = S3Transcript.parse(payload)) {
            is S3Update.Failure -> {
                complete(Result.failure(S3Exception(update.code, update.message)))
            }
            is S3Update.Transcript -> {
                Log.d(TAG, if (update.isFinal) "final ${update.text.length} chars" else "partial ${update.text.length} chars")
                if (update.isFinal) {
                    val spoken = if (update.text.isNotEmpty()) {
                        update.text
                    } else {
                        lastPartial.takeIf { it.isNotEmpty() }
                    }
                    if (spoken != null) {
                        mergeFinal(spoken)
                        lastPartial = ""
                        onText?.invoke(spoken, true)
                    }
                    if (ended) {
                        Log.d(TAG, "final result")
                        complete(Result.success(joinedText()))
                    }
                } else if (update.text.isNotEmpty()) {
                    lastPartial = update.text
                    onText?.invoke(update.text, false)
                }
            }
            null -> {
                Log.d(TAG, "s3 skip fields=${S3Transcript.fieldNums(payload)}")
            }
        }
    }

    private fun mergeFinal(text: String) {
        val current = committed.toString()
        if (current.isNotEmpty() && text.startsWith(current)) {
            committed.setLength(0)
            committed.append(text)
            return
        }
        if (current.isEmpty()) {
            committed.append(text)
            return
        }
        if (!current.endsWith(' ') && !text.startsWith(' ')) committed.append(' ')
        committed.append(text)
    }

    private fun joinedText(): String {
        val done = committed.toString()
        if (done.isNotEmpty()) return done
        return lastPartial
    }

    private fun readFully(src: java.io.InputStream, buf: ByteArray): Int {
        var off = 0
        while (off < buf.size) {
            val n = src.read(buf, off, buf.size - off)
            if (n == -1) break
            off += n
        }
        return off
    }

    private fun complete(r: Result<String>) {
        if (finished) return
        finished = true
        queue.put(END) // wakes the writer, which stops
        onDone(r)
    }

    companion object {
        private const val TAG = "S3Stream"
        private val END = ByteArray(0)
        private val GRPC_TYPE = "application/grpc".toMediaType()
    }
}

// ---- request encoding ----
// Protobuf writes fields in number order, extensions among them, so these do too: the bytes match
// what Gboard 18.5.3's S3HeaderProducer and S3RequestMutator produce for a voice-typing session.

/**
 * aatd header: recognizer name, then extensions aatf (locales), aasw (audio), aatb (client),
 * aawg (recognizer options) and aatk. [elapsedMs] runs from the session start, like Gboard's
 * stopwatch.
 */
internal fun s3Header(r: S3Request, elapsedMs: Long): ByteArray {
    // Gboard renames these primary locales for the server; secondary ones go as they are.
    val primary = when (r.language) {
        "zh-CN" -> "zh-Hans"
        "zh-TW" -> "zh-Hant"
        "zh-HK" -> "yue"
        else -> r.language
    }
    fun locale(tag: String) = Pb.str(1, tag) + Pb.int(2, 1)
    val aatf = r.extraLanguages.filter { it != r.language }.distinct()
        .fold(Pb.msg(2, locale(primary))) { acc, tag -> acc + Pb.msg(4, locale(tag)) } +
        Pb.bool(20, true)
    // 16 kHz, OGG_OPUS (10), one channel.
    val aasw = Pb.f32(2, 16000.0f) + Pb.int(3, 10) + Pb.int(4, 1) + Pb.int(9, elapsedMs)
    val aatb = Pb.str(2, GoogleSpeechIdentity.CLIENT) + Pb.str(8, "Android") +
        Pb.str(9, android.os.Build.DISPLAY ?: "") + Pb.str(10, GoogleSpeechIdentity.VERSION) +
        Pb.str(11, android.os.Build.MODEL ?: "") +
        (r.triggerApp?.takeIf { it.isNotEmpty() }?.let { Pb.str(16, it) } ?: ByteArray(0)) +
        Pb.msg(22, Pb.bool(1, false)) + Pb.int(26, 1)
    // f7 is 2 when Gboard's "Block offensive words" is on. f40, f91.2 and aatf f20 follow
    // Gboard's server-tuned flags, whose live values aren't known; these are their defaults.
    val aawg = Pb.msg(1, Pb.bool(4, false)) + Pb.bool(5, true) +
        Pb.int(7, if (r.maskOffensiveWords) 2 else 0) + Pb.bool(13, true) + Pb.bool(20, true) +
        Pb.bool(40, false) + Pb.bool(41, true) + Pb.str(50, GoogleSpeechIdentity.ROUTING_KEY) +
        Pb.msg(91, Pb.bool(2, true))
    val recognizer = if (r.extraLanguages.any { it != r.language }) {
        GoogleSpeechIdentity.MULTI_RECOGNIZER
    } else {
        GoogleSpeechIdentity.RECOGNIZER
    }
    return Pb.str(1, recognizer) + Pb.bool(2, true) +
        Pb.msg(1203, Pb.str(1, "")) +
        Pb.msg(293000, aatf) + Pb.msg(293100, aasw) + Pb.msg(294000, aatb) +
        Pb.msg(294500, aawg) + Pb.msg(29735924, Pb.int(1, 500))
}

/** aatd audio: aasw with the send time, then aasv with the Ogg bytes. */
internal fun s3Audio(chunk: ByteArray, elapsedMs: Long): ByteArray =
    Pb.msg(293100, Pb.int(9, elapsedMs)) + Pb.msg(293101, Pb.bytes(1, chunk))

/** aatd end of data. */
internal val S3_END: ByteArray = Pb.bool(2, true) + Pb.bool(3, true)

/** gRPC frame: 1-byte compressed flag + 4-byte big-endian length + payload. */
internal fun grpcFrame(payload: ByteArray): ByteArray =
    byteArrayOf(0, (payload.size shr 24).toByte(), (payload.size shr 16).toByte(),
        (payload.size shr 8).toByte(), payload.size.toByte()) + payload

/** Cuts bytes arriving in any lengths into [size]-byte pieces; [drain] returns what is left. */
internal class Chunker(private val size: Int) {
    private val buf = java.io.ByteArrayOutputStream()

    fun add(bytes: ByteArray): List<ByteArray> {
        buf.write(bytes)
        if (buf.size() < size) return emptyList()
        val all = buf.toByteArray()
        val whole = all.size / size * size
        buf.reset()
        buf.write(all, whole, all.size - whole)
        return (0 until whole step size).map { all.copyOfRange(it, it + size) }
    }

    fun drain(): List<ByteArray> =
        buf.toByteArray().also { buf.reset() }.let { if (it.isEmpty()) emptyList() else listOf(it) }
}

/** Rambler's user intents (aats): how the server read the speech. Every one goes into the field. */
object UserIntent {
    const val DICTATION = 0
    const val EDIT = 1
    const val EDIT_HISTORY = 2
    const val REWRITE = 3
    const val COMPOSE = 4
    const val RAMBLE = 5
    const val RAMBLE_HISTORY = 6
}

/** [grpcStatus] is the gRPC status code, -1 when the response broke the protocol. */
class S3Exception(val grpcStatus: Int, message: String) : Exception("gRPC $grpcStatus: $message")

/** The gRPC status an HTTP error stands for, per the gRPC HTTP/2 spec; 429 is quota here. */
internal fun grpcStatusOf(http: Int): Int = when (http) {
    400 -> 13 // INTERNAL
    401 -> 16 // UNAUTHENTICATED
    403 -> 7 // PERMISSION_DENIED
    404 -> 12 // UNIMPLEMENTED
    429 -> 8 // RESOURCE_EXHAUSTED
    502, 503, 504 -> 14 // UNAVAILABLE
    else -> 2 // UNKNOWN
}

object S3 {
    /**
     * One client for every session, so a dictation reuses the last one's connection, as Gboard's
     * gRPC channel does, instead of a new TLS handshake each time.
     */
    val client: OkHttpClient by lazy { newClient() }

    /**
     * Drops the idle connections, which a new network leaves dead: a session sent on one would
     * wait for an answer that never comes.
     */
    fun watchNetwork(@Suppress("UNUSED_PARAMETER") context: android.content.Context) {
        context.getSystemService(ConnectivityManager::class.java)
            .registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) = client.connectionPool.evictAll()
                override fun onLost(network: Network) = client.connectionPool.evictAll()
            })
    }

    private fun newClient(): OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        // Live S3Bidi is quiet between partials; a read/write deadline or HTTP/2 PING
        // is what surfaces as OkHttp's "stream was reset: PROTOCOL_ERROR".
        .readTimeout(0, TimeUnit.SECONDS)
        .writeTimeout(0, TimeUnit.SECONDS)
        .retryOnConnectionFailure(false)
        .protocols(listOf(Protocol.HTTP_2, Protocol.HTTP_1_1))
        .build()
}
