"""Register before QApplication. Browser widgets stay lazy."""


def ensure_rouge_scheme_registered():
    from PySide6.QtWebEngineCore import QWebEngineUrlScheme as Scheme

    if Scheme.schemeByName(b"rouge").name():
        return
    scheme = Scheme(b"rouge")
    scheme.setSyntax(Scheme.Syntax.Host)
    flags = Scheme.Flag
    scheme.setFlags(flags.SecureScheme | flags.LocalAccessAllowed | flags.CorsEnabled | flags.FetchApiAllowed)
    Scheme.registerScheme(scheme)
