package ir.hesabix.ion.speech

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class S3TranscriptTest {
    @Test
    fun finalHypothesis() {
        val payload = envelope(Pb.msg(3, hypothesis("hello")))
        val update = S3Transcript.parse(payload)
        assertEquals(S3Update.Transcript("hello", true), update)
    }

    @Test
    fun partialHypothesis() {
        val payload = envelope(Pb.msg(7, hypothesis("hel")))
        val update = S3Transcript.parse(payload)
        assertEquals(S3Update.Transcript("hel", false), update)
    }

    @Test
    fun partialParts() {
        val parts = Pb.msg(1, Pb.str(1, "hel")) + Pb.msg(1, Pb.str(1, "lo"))
        val payload = envelope(Pb.msg(4, parts))
        val update = S3Transcript.parse(payload)
        assertEquals(S3Update.Transcript("hello", false), update)
    }

    @Test
    fun prefersFinalWhenBothPresent() {
        val recognition = Pb.msg(3, hypothesis("final")) + Pb.msg(7, hypothesis("partial"))
        val payload = envelope(recognition)
        val update = S3Transcript.parse(payload)
        assertEquals(S3Update.Transcript("final", true), update)
    }

    @Test
    fun firstHypothesisOfTheList() {
        val abiw = Pb.msg(3, Pb.str(1, "hello")) + Pb.msg(3, Pb.str(1, "ignored"))
        val payload = envelope(Pb.msg(7, abiw))
        val update = S3Transcript.parse(payload)
        assertEquals(S3Update.Transcript("hello", false), update)
    }

    @Test
    fun fieldFiveIsAPartialFallback() {
        val payload = envelope(Pb.msg(5, hypothesis("mid")))
        val update = S3Transcript.parse(payload)
        assertEquals(S3Update.Transcript("mid", false), update)
    }

    @Test
    fun statusError() {
        val payload = Pb.int(1, 2) + Pb.int(2, 14) + Pb.str(3, "unavailable")
        val update = S3Transcript.parse(payload)
        assertTrue(update is S3Update.Failure)
        update as S3Update.Failure
        assertEquals(14, update.code)
        assertEquals("unavailable", update.message)
    }

    private fun hypothesis(text: String): ByteArray = Pb.msg(3, Pb.str(1, text))

    private fun envelope(recognition: ByteArray): ByteArray =
        Pb.int(1, 0) + Pb.msg(1253625, Pb.msg(1, recognition))
}
