"""Hindi and Marathi for the server's own messages.

apps/core/message_catalog.json holds each English text with its Hindi and Marathi. A text may hold {name}
placeholders for names, amounts and dates; those values are copied into the translation as they are.
Text that is not in the catalog stays English. Django's own messages (password rules and so on) come from
Django's shipped translations, not from here.
"""
import json
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)

LANGS = ('hi', 'mr')
_FILE = Path(__file__).with_name('message_catalog.json')
_FIELD = re.compile(r'\{(\w+)\}')

_by_text = {}    # English text -> entry
_patterns = []   # (regex, entry) for texts with placeholders, most specific first


def _regex(template):
    parts, last = [], 0
    for m in _FIELD.finditer(template):
        parts.append(re.escape(template[last:m.start()]))
        parts.append(f'(?P<{m.group(1)}>.+?)')
        last = m.end()
    parts.append(re.escape(template[last:]))
    return re.compile('^' + ''.join(parts) + '$', re.S)


def _load():
    try:
        entries = json.loads(_FILE.read_text(encoding='utf-8'))['messages']
    except (OSError, ValueError, KeyError):
        log.exception('message catalog could not be read: %s', _FILE)
        return
    found = []
    for entry in entries:
        english = entry.get('en', '')
        if not english:
            continue
        _by_text[english] = entry
        if _FIELD.search(english):
            try:
                found.append((len(_FIELD.sub('', english)), _regex(english), entry))
            except re.error:
                log.error('message catalog: bad placeholders in %r', english)
    found.sort(key=lambda item: -item[0])   # the text with the most fixed words is tried first
    _patterns.extend((rx, entry) for _, rx, entry in found)


_load()


def translate(text, lang):
    """The Hindi or Marathi of an English message, or the text itself when it is not in the catalog."""
    if lang not in LANGS or not isinstance(text, str) or not text:
        return text
    entry = _by_text.get(text)
    if entry is not None and not _FIELD.search(text):
        return entry.get(lang) or text
    for rx, entry in _patterns:
        m = rx.match(text)
        if m:
            try:
                return (entry.get(lang) or text).format(**m.groupdict())
            except (KeyError, IndexError, ValueError):
                return text
    return text


def translate_data(data, lang):
    if isinstance(data, str):
        return translate(data, lang)
    if isinstance(data, list):
        return [translate_data(v, lang) for v in data]
    if isinstance(data, dict):
        return {k: translate_data(v, lang) for k, v in data.items()}
    return data


def tr(template, lang, **values):
    """For text built in code: tr('Hello {name},', lang, name=name). English when there is no translation."""
    entry = _by_text.get(template)
    text = (entry.get(lang) if entry is not None and lang in LANGS else None) or template
    return text.format(**values)


def lang_of(request):
    code = (getattr(request, 'LANGUAGE_CODE', '') or 'en')[:2].lower()
    return code if code in LANGS else 'en'