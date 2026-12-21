package ir.hesabix.ion.speech

import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * One in-field dictation: microphone → Opus → S3Bidi, with partial/final text
 * as it arrives. Owns the mic for the session; Flutter only starts and stops.
 */
class DictationSession(
    private val language: String,
    private val listener: Listener,
) {
    interface Listener {
        fun onPartial(text: String)
        fun onFinal(text: String)
        fun onLevel(level: Double)
        fun onError(code: String, message: String)
        fun onEnded()
    }

    @Volatile private var running = false
    private val meter = PcmLevelMeter()
    private val closed = AtomicBoolean(false)
    private var recorder: AudioRecord? = null
    private var encoder: OggOpusEncoder? = null
    private var stream: S3SpeechStream? = null
    private var audioThread: Thread? = null
    private val done = CountDownLatch(1)

    fun start() {
        if (Build.VERSION.SDK_INT < 29) {
            throw DictationStartException("CODEC", "Opus encoder requires Android 10")
        }
        val encoder = try {
            OggOpusEncoder()
        } catch (e: Exception) {
            throw DictationStartException("CODEC", e.message ?: e.javaClass.simpleName, e)
        }
        val recorder = try {
            openRecorder()
        } catch (e: SecurityException) {
            encoder.flush()
            throw DictationStartException("MIC", e.message ?: "microphone denied", e)
        } catch (e: Exception) {
            encoder.flush()
            throw DictationStartException("MIC", e.message ?: e.javaClass.simpleName, e)
        }
        val request = S3Request(language = language)
        val stream = S3SpeechStream(
            request,
            onDone = { result ->
                val fail = result.exceptionOrNull()
                if (fail != null && !closed.get()) {
                    running = false
                    releaseMic()
                    emitError(fail)
                    end()
                }
                done.countDown()
            },
            onText = { text, isFinal ->
                if (!closed.get()) {
                    if (isFinal) listener.onFinal(text) else listener.onPartial(text)
                }
            },
        )
        this.encoder = encoder
        this.recorder = recorder
        this.stream = stream
        stream.start()
        try {
            recorder.startRecording()
        } catch (e: Exception) {
            stream.cancel()
            releaseMic()
            encoder.flush()
            throw DictationStartException("MIC", e.message ?: e.javaClass.simpleName, e)
        }
        meter.reset()
        running = true
        audioThread = Thread({ captureLoop() }, "ion-dictation-audio").also { it.start() }
    }

    fun stop() {
        if (closed.get()) return
        running = false
        joinAudio()
        try {
            val tail = encoder?.flush() ?: ByteArray(0)
            if (tail.isNotEmpty()) stream?.feed(tail)
            stream?.finish()
            if (!done.await(15, TimeUnit.SECONDS)) {
                stream?.cancel()
                emitError(IllegalStateException("dictation timed out"))
            }
        } catch (e: Exception) {
            stream?.cancel()
            emitError(e)
        } finally {
            releaseMic()
            end()
        }
    }

    fun cancel() {
        if (closed.get()) return
        running = false
        stream?.cancel()
        joinAudio()
        try {
            encoder?.flush()
        } catch (_: Exception) {
        }
        releaseMic()
        done.countDown()
        end()
    }

    private fun captureLoop() {
        val rec = recorder ?: return
        val enc = encoder ?: return
        val s3 = stream ?: return
        // Gboard measures level every 32 ms and encodes 64 ms as one Ogg page, so the
        // server can emit composing partials while the user is still speaking.
        val chunk = ByteArray(LEVEL_BYTES)
        val pcm = ByteArray(ENCODE_BYTES)
        var fill = 0
        try {
            while (running) {
                val n = rec.read(chunk, 0, chunk.size)
                if (n < 0) break
                if (n == 0) continue
                listener.onLevel(meter.add(chunk, n))
                var at = 0
                while (at < n && running) {
                    val k = minOf(n - at, pcm.size - fill)
                    System.arraycopy(chunk, at, pcm, fill, k)
                    fill += k
                    at += k
                    if (fill == pcm.size) {
                        fill = 0
                        val encoded = enc.encode(pcm.copyOf())
                        if (encoded.isNotEmpty()) s3.feed(encoded)
                    }
                }
            }
            if (fill > 0) {
                val encoded = enc.encode(pcm.copyOf(fill))
                if (encoded.isNotEmpty()) s3.feed(encoded)
            }
        } catch (_: Exception) {
            running = false
        }
    }

    private fun joinAudio() {
        val thread = audioThread ?: return
        audioThread = null
        try {
            thread.join(1_000)
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
        }
    }

    private fun releaseMic() {
        val rec = recorder ?: return
        recorder = null
        try {
            rec.stop()
        } catch (_: Exception) {
        }
        try {
            rec.release()
        } catch (_: Exception) {
        }
    }

    private fun emitError(error: Throwable) {
        if (closed.get()) return
        val mapped = mapError(error)
        listener.onError(mapped.first, mapped.second)
    }

    private fun end() {
        if (!closed.compareAndSet(false, true)) return
        listener.onEnded()
    }

    companion object {
        private const val SAMPLE_RATE = 16_000
        private const val LEVEL_BYTES = 1_024 // 32 ms of PCM16 mono
        private const val ENCODE_BYTES = 2_048 // 64 ms, one Ogg page as Gboard does

        internal fun pcmRms(chunk: ByteArray, length: Int): Double {
            val samples = length / 2
            if (samples <= 0) return 0.0
            var sum = 0.0
            var sumSq = 0.0
            var i = 0
            while (i + 1 < length) {
                val raw = (chunk[i].toInt() and 0xff) or (chunk[i + 1].toInt() shl 8)
                val sample = if (raw >= 32768) raw - 65536 else raw
                sum += sample.toDouble()
                sumSq += (sample * sample).toDouble()
                i += 2
            }
            val mean = sum / samples
            val variance = (sumSq / samples - mean * mean).coerceAtLeast(0.0)
            return kotlin.math.sqrt(variance) / 32768.0
        }

        private fun openRecorder(): AudioRecord {
            val min = AudioRecord.getMinBufferSize(
                SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
            )
            if (min <= 0) {
                throw DictationStartException("MIC", "no audio record buffer")
            }
            val buffer = min.coerceAtLeast(ENCODE_BYTES) * 2
            val sources = intArrayOf(
                MediaRecorder.AudioSource.VOICE_RECOGNITION,
                MediaRecorder.AudioSource.MIC,
            )
            var last: Exception? = null
            for (source in sources) {
                var rec: AudioRecord? = null
                try {
                    rec = AudioRecord(
                        source,
                        SAMPLE_RATE,
                        AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT,
                        buffer,
                    )
                    if (rec.state == AudioRecord.STATE_INITIALIZED) return rec
                    rec.release()
                } catch (e: Exception) {
                    last = e
                    try {
                        rec?.release()
                    } catch (_: Exception) {
                    }
                }
            }
            throw last ?: DictationStartException("MIC", "microphone failed")
        }

        internal fun mapError(error: Throwable): Pair<String, String> {
            val message = error.message?.trim().orEmpty()
            return when (error) {
                is DictationStartException -> error.code to (message.ifEmpty { error.code })
                is SecurityException -> "MIC" to (message.ifEmpty { "microphone denied" })
                is S3Exception -> "STT" to (message.ifEmpty { "gRPC ${error.grpcStatus}" })
                is CodecStalled -> "CODEC" to (message.ifEmpty { "encoder stalled" })
                is IOException -> {
                    val network = if (message.contains("PROTOCOL_ERROR", ignoreCase = true) ||
                        message.contains("stream was reset", ignoreCase = true)
                    ) {
                        "اتصال دیکته قطع شد."
                    } else {
                        message.ifEmpty { "network" }
                    }
                    "NETWORK" to network
                }
                else -> "STT" to (message.ifEmpty { error.javaClass.simpleName })
            }
        }
    }
}

class DictationStartException(
    val code: String,
    message: String,
    cause: Throwable? = null,
) : IOException(message, cause)

/** Adaptive 0..1 speech meter. Same noise-floor follower as the Dart client. */
private class PcmLevelMeter {
    private var noiseDb = -36.0
    private var peakDb = -18.0
    private var primed = false
    private var value = 0.0

    fun reset() {
        noiseDb = -36.0
        peakDb = -18.0
        primed = false
        value = 0.0
    }

    fun add(chunk: ByteArray, length: Int): Double {
        val rms = DictationSession.pcmRms(chunk, length)
        val db = 20.0 * kotlin.math.ln(rms.coerceIn(1e-6, 1.0)) / kotlin.math.ln(10.0)
        if (!primed) {
            noiseDb = db
            peakDb = db + MIN_SPAN_DB
            primed = true
            value = 0.0
            return value
        }
        if (db < noiseDb) {
            noiseDb = db
        } else {
            noiseDb += (db - noiseDb) * 0.02
        }
        if (db > peakDb) {
            peakDb = db
        } else {
            peakDb -= 0.45
        }
        if (peakDb < noiseDb + MIN_SPAN_DB) {
            peakDb = noiseDb + MIN_SPAN_DB
        }
        val span = maxOf(peakDb - noiseDb, MIN_SPAN_DB)
        val raw = ((db - noiseDb) / span).coerceIn(0.0, 1.0)
        val mix = if (raw > value) 0.7 else 0.32
        value += (raw - value) * mix
        return value
    }

    companion object {
        private const val MIN_SPAN_DB = 8.0
    }
}
