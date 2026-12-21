package ir.hesabix.ion.speech

import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

object GoogleDictation {
    private const val PCM_CHUNK = 8192

    fun transcribe(pcm: ByteArray, languageTag: String, triggerApp: String): Result<String> {
        if (pcm.isEmpty()) return Result.failure(IllegalArgumentException("empty pcm"))
        val request = S3Request(language = languageTag, triggerApp = triggerApp)
        val latch = CountDownLatch(1)
        val outcome = AtomicReference<Result<String>?>(null)
        val stream = S3SpeechStream(request, onDone = { result ->
            outcome.set(result)
            latch.countDown()
        })
        return try {
            val encoder = OggOpusEncoder()
            stream.start()
            var offset = 0
            while (offset < pcm.size) {
                val end = minOf(offset + PCM_CHUNK, pcm.size)
                val encoded = encoder.encode(pcm.copyOfRange(offset, end))
                if (encoded.isNotEmpty()) stream.feed(encoded)
                offset = end
            }
            val tail = encoder.flush()
            if (tail.isNotEmpty()) stream.feed(tail)
            stream.finish()
            if (!latch.await(120, TimeUnit.SECONDS)) {
                stream.cancel()
                Result.failure(IllegalStateException("dictation timed out"))
            } else {
                outcome.get() ?: Result.failure(IllegalStateException("no result"))
            }
        } catch (e: Exception) {
            stream.cancel()
            Result.failure(e)
        }
    }
}