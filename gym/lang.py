# Copyright (c) 2026 Scroll Tech Labs LLC. All rights reserved. Proprietary and confidential; see LICENSE.
"""Tiny, deterministic, stdlib-only language detector (English vs Spanish).

It counts high-frequency function words. It is deliberately simple so buyers can
audit it in one screen. Words that are common in BOTH languages ("a", "no", "me",
"e", "o", "y"... ) are excluded so code-switching does not tip the result.
"""
import re
import unicodedata

ES_WORDS = set("""
de la que el en los del se las por un para con una su al es lo como mas pero sus le ya
este si porque esta entre cuando muy sin sobre tambien hasta hay donde quien desde todo nos
durante todos uno les ni contra otros ese eso ante ellos esto antes algunos unos yo otro
otras otra tanto esa estos mucho quienes nada muchos cual poco ella estar estas algunas algo
nosotros mi mis tu tus usted ustedes favor gracias hola necesitamos necesita necesito documento
documentos cuenta su sus le podemos puede pueden por favor recibimos enviar envie envienos
mande mandar nuevo nueva hoy manana saludos estimado estimada buenos buenas dias tardes
recuerde renovar renovacion poliza seguro llamar confirmar confirme cambio cambiar banco
solicitud vencido vencida falta faltan copia original certificada declaracion impuestos
""".split())

EN_WORDS = set("""
the and to of in is you that it for on with as your be are this we please have our will
can from by at an or need thank thanks hi hello dear send sent received receive account
change bank request today tomorrow regards best call confirm confirmed policy renewal renew
reminder still missing copy document documents return tax would could should just let know
us they them their there here what when which who how was were been has had do does did not
""".split())

_TOKEN = re.compile(r"[a-z]+")


def _fold(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def scores(text):
    toks = _TOKEN.findall(_fold(text))
    es = sum(1 for t in toks if t in ES_WORDS)
    en = sum(1 for t in toks if t in EN_WORDS)
    return es, en


def detect(text):
    """Return 'es', 'en' or 'unknown'.

    A language wins only with at least 2 hits and a 1.5x margin over the other,
    so a Spanish message with one English loanword ("el W-2", "el refund") still
    reads as Spanish, and a one-word "ok" reads as unknown.
    """
    es, en = scores(text)
    if es >= 2 and es >= 1.5 * en:
        return "es"
    if en >= 2 and en >= 1.5 * es:
        return "en"
    return "unknown"
