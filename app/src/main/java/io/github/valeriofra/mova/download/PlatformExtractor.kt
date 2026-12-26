package io.github.valeriofra.mova.download

import io.github.valeriofra.mova.core.extractor.ExtractionFailure
import io.github.valeriofra.mova.core.extractor.ExtractionResult
import io.github.valeriofra.mova.core.extractor.MediaExtractor
import io.github.valeriofra.mova.core.link.LinkRecognizer
import io.github.valeriofra.mova.core.model.ContentKind
import io.github.valeriofra.mova.core.model.Platform
import kotlinx.coroutines.CancellationException

/**
 * Escolhe o melhor caminho por plataforma. Instagram (post/Reel): primeiro a
 * página pública (sem login, no WebView); se não der, o yt-dlp. Facebook:
 * yt-dlp; se ele não achar o vídeo, a página pública (versão de computador).
 * Demais: yt-dlp e, para sites que ele não conhece, a página.
 */
class PlatformExtractor(
    private val ytDlp: YtDlpEngine,
    private val instagram: InstagramWebExtractor,
    private val webFinder: WebVideoFinder,
) : MediaExtractor {

    private val recognizer = LinkRecognizer()

    /**
     * Se o yt-dlp não reconhece o site (ex.: Kwai), procura o vídeo na própria
     * página, num navegador invisível.
     */
    private suspend fun withPageFallback(
        url: String,
        primary: ExtractionResult,
        reasons: Set<ExtractionFailure> = PAGE_FALLBACK,
        asDesktop: Boolean = false,
    ): ExtractionResult {
        if (primary !is ExtractionResult.Failure || primary.reason !in reasons) return primary
        val page = try {
            webFinder.find(url, asDesktop)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {
            ExtractionResult.Failure(ExtractionFailure.UNKNOWN, e.toString())
        }
        if (page !is ExtractionResult.Failure) return page
        return ExtractionResult.Failure(
            primary.reason,
            listOfNotNull(
                primary.message?.let { "yt-dlp ${ytDlp.version().orEmpty()}: $it" },
                page.message?.let { "Página: $it" },
            ).joinToString("\n"),
        )
    }

    override suspend fun extract(url: String, allowPlaylist: Boolean): ExtractionResult {
        val link = recognizer.recognize(url)
        val code = link?.contentId
        val isInstagramPost = link?.platform == Platform.INSTAGRAM && code != null &&
            link.kind in setOf(ContentKind.POST, ContentKind.SHORT_VIDEO, ContentKind.VIDEO)
        if (link?.platform == Platform.FACEBOOK) {
            // O yt-dlp às vezes não acha o vídeo de um post público ("No video found",
            // classificado como "exige login"): a página aberta no aparelho costuma ter.
            return withPageFallback(url, ytDlp.extract(url, allowPlaylist), FACEBOOK_PAGE_FALLBACK, asDesktop = true)
        }
        if (!isInstagramPost) return withPageFallback(url, ytDlp.extract(url, allowPlaylist))

        val public = try {
            instagram.extract(code)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {
            ExtractionResult.Failure(ExtractionFailure.UNKNOWN, e.toString())
        }
        if (public !is ExtractionResult.Failure) return public

        val viaYtDlp = ytDlp.extract(url, allowPlaylist)
        if (viaYtDlp !is ExtractionResult.Failure) return viaYtDlp
        // Mantém o motivo do yt-dlp e junta as duas mensagens para diagnóstico.
        val reason = if (viaYtDlp.reason == ExtractionFailure.UNKNOWN) public.reason else viaYtDlp.reason
        return ExtractionResult.Failure(
            reason,
            listOfNotNull(
                public.message?.let { "Página pública: $it" },
                viaYtDlp.message?.let { "yt-dlp ${ytDlp.version().orEmpty()}: $it" },
            ).joinToString("\n"),
        )
    }

    private companion object {
        val PAGE_FALLBACK = setOf(ExtractionFailure.UNSUPPORTED, ExtractionFailure.UNKNOWN)
        val FACEBOOK_PAGE_FALLBACK = PAGE_FALLBACK + ExtractionFailure.LOGIN_REQUIRED
    }
}
