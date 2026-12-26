package io.github.valeriofra.mova.core.extractor

import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class WebPageVideoTest {

    private fun evaluate(json: String) = JsonPrimitive(json).toString() // como o evaluateJavascript devolve

    @Test
    fun prefersPlayerMp4OverPageData() {
        val result = WebPageVideo.parse(
            evaluate(
                """{"urls":[
                  {"url":"https://cdn.exemplo/preview.mp4","kind":"page"},
                  {"url":"https://cdn.exemplo/stream.m3u8","kind":"meta"},
                  {"url":"https://cdn.exemplo/video.mp4?t=1","kind":"video"}
                ],"title":"Vídeo do Kwai","thumbnail":"https://cdn.exemplo/capa.jpg","page":"https://www.kwai.com/@u/video/1"}""",
            ),
            fallbackTitle = "Kwai",
        )!!
        assertEquals(true, result.fromPlayer)
        assertEquals("https://cdn.exemplo/video.mp4?t=1", result.result.media.directUrl)
        assertEquals("Vídeo do Kwai", result.result.media.title)
        assertEquals("https://cdn.exemplo/capa.jpg", result.result.media.thumbnailUrl)
    }

    @Test
    fun usesPageDataWhenThereIsNoPlayer() {
        val result = WebPageVideo.parse(
            evaluate("""{"urls":[{"url":"https://cdn.exemplo/a.json","kind":"page"},{"url":"https://cdn.exemplo/b.mp4","kind":"page"}],"title":""}"""),
            fallbackTitle = "Kwai",
        )!!
        assertEquals(false, result.fromPlayer)
        assertEquals("https://cdn.exemplo/b.mp4", result.result.media.directUrl)
        assertEquals("Kwai", result.result.media.title)
    }

    @Test
    fun facebookPrefersFullFileInHd() {
        // Facebook: player em blob: (ignorado), pedaços DASH só de vídeo nos dados
        // e o arquivo completo (com áudio) em SD e HD.
        val result = WebPageVideo.parse(
            evaluate(
                """{"urls":[
                  {"url":"https://video.xx.fbcdn.net/sd_n.mp4?oe=1","kind":"full-sd"},
                  {"url":"https://video.xx.fbcdn.net/dash_video_only.mp4?bytestart=0","kind":"page"},
                  {"url":"https://video.xx.fbcdn.net/hd_n.mp4?oe=1","kind":"full-hd"}
                ],"title":"Vídeo do Facebook","page":"https://www.facebook.com/watch/?v=1"}""",
            ),
            fallbackTitle = "facebook.com",
        )!!
        assertEquals(true, result.fromPlayer)
        assertEquals("https://video.xx.fbcdn.net/hd_n.mp4?oe=1", result.result.media.directUrl)
    }

    @Test
    fun fullFileWinsOverPlayer() {
        val result = WebPageVideo.parse(
            evaluate(
                """{"urls":[
                  {"url":"https://cdn.exemplo/player.mp4","kind":"video"},
                  {"url":"https://cdn.exemplo/completo_sd.mp4","kind":"full-sd"}
                ],"title":"x"}""",
            ),
            fallbackTitle = "x",
        )!!
        assertEquals("https://cdn.exemplo/completo_sd.mp4", result.result.media.directUrl)
    }

    @Test
    fun nothingFoundReturnsNull() {
        assertNull(WebPageVideo.parse(evaluate("""{"urls":[],"title":"x"}"""), "x"))
        assertNull(WebPageVideo.parse("null", "x"))
        assertNull(WebPageVideo.parse(null, "x"))
    }
}
