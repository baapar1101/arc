package ir.hesabix.ion.speech

/**
 * Decodes one S3 response payload into a transcript update.
 *
 * Gboard's S3AsrClient (`tgw` / news3) reads extension 1253625 (`aawe`) field 1
 * as a RecognitionEvent (`abiu`):
 *   - field 3 (`d`, bit 4): final `abiw` hypothesis list
 *   - field 7 (`f`, bit 32): partial `abiw` hypothesis list
 *   - field 4 (`e`, bit 8): partial `abiq` parts, concatenated
 * Each `abiw` has repeated field 3 (`abin` span) whose field 1 is the text.
 * Gboard then `setComposingText` on partials and `commitText` on finals.
 */
internal sealed class S3Update {
    data class Transcript(val text: String, val isFinal: Boolean) : S3Update()
    data class Failure(val code: Int, val message: String) : S3Update()
}

internal object S3Transcript {
    private const val EXT_RESULTS = 1253625
    private const val EXT_VOICE_ACTION = 74956224
    private const val INTENT_DICTATION = 0

    fun parse(payload: ByteArray): S3Update? {
        val status = Pb.firstVarint(payload, 1)
        if (status != null && status != 0L && status != 1L) {
            val code = (Pb.firstVarint(payload, 2) ?: -1).toInt()
            val msg = Pb.first(payload, 3)?.toString(Charsets.UTF_8) ?: ""
            return S3Update.Failure(code, msg)
        }
        val aawe = Pb.first(payload, EXT_RESULTS) ?: return null
        val recognition = Pb.first(aawe, 1) ?: return null
        recognitionFinal(recognition)?.let { return S3Update.Transcript(it, true) }
        recognitionPartial(recognition)?.let { return S3Update.Transcript(it, false) }
        return null
    }

    /** Field numbers in [payload], for logcat when a live frame is skipped. */
    fun fieldNums(payload: ByteArray): List<Int> =
        Pb.decode(payload)?.map { it.num } ?: emptyList()

    private fun recognitionFinal(recognition: ByteArray): String? {
        val abiw = Pb.first(recognition, 3) ?: return null
        return hypothesis(abiw)
    }

    private fun recognitionPartial(recognition: ByteArray): String? {
        Pb.first(recognition, 7)?.let { hypothesis(it) }?.let { return it }
        val parts = Pb.first(recognition, 4)
        if (parts != null) {
            val joined = Pb.fields(parts, 1)
                .mapNotNull { Pb.first(it, 1)?.toString(Charsets.UTF_8) }
                .joinToString("")
            if (joined.isNotEmpty()) return joined
        }
        return Pb.first(recognition, 5)?.let { hypothesis(it) }
    }

    private fun hypothesis(abiw: ByteArray): String? {
        for (abin in Pb.fields(abiw, 3)) {
            val text = Pb.first(abin, 1)?.toString(Charsets.UTF_8) ?: continue
            if (text.isNotEmpty()) return spokenText(abin, text)
        }
        val abiv = Pb.first(abiw, 5) ?: return null
        val inner = Pb.first(abiv, 1) ?: return null
        val text = Pb.first(inner, 1)?.toString(Charsets.UTF_8) ?: return null
        return spokenText(inner, text)
    }

    /**
     * For compose/rewrite/answer, Gboard inserts the user's words (voice-action
     * field 1), never the model answer. Dictation keeps the span text.
     */
    private fun spokenText(span: ByteArray, fallback: String): String {
        val voiceAction = Pb.first(span, EXT_VOICE_ACTION) ?: return fallback
        val intent = (Pb.firstVarint(voiceAction, 4) ?: 0L).toInt()
        val transcript = Pb.first(voiceAction, 1)?.toString(Charsets.UTF_8)
        return if (intent != INTENT_DICTATION && !transcript.isNullOrEmpty()) {
            transcript
        } else {
            fallback
        }
    }
}
