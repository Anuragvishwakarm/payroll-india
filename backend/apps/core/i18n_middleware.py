"""Translates the server's own error messages (400-499 JSON replies under /api/) into Hindi or Marathi.

The language comes from LocaleMiddleware, which reads Accept-Language; the Next.js proxy sends the language
chosen in the app. Anything that goes wrong here leaves the reply as it was, in English.
"""
import json
import logging

from .i18n import LANGS, lang_of, translate_data

log = logging.getLogger(__name__)


class TranslateErrorsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            lang = lang_of(request)
            if (lang in LANGS and 400 <= response.status_code < 500 and request.path.startswith('/api/')
                    and not response.streaming and 'json' in response.get('Content-Type', '')):
                data = json.loads(response.content)
                response.content = json.dumps(translate_data(data, lang), ensure_ascii=False).encode('utf-8')
        except Exception:
            log.exception('could not translate an error reply')
        return response