"""Small deterministic desktop requests; compound/ambiguous tasks use tool planning."""
import ipaddress
import re
from urllib.parse import quote, urlsplit, urlunsplit
from ..agent.intent import normalized_command, explicit_example_only


_SITES = {
    'facebook': 'https://www.facebook.com/',
    'فيسبوك': 'https://www.facebook.com/', 'الفيسبوك': 'https://www.facebook.com/',
    'فيس بوك': 'https://www.facebook.com/', 'الفيس بوك': 'https://www.facebook.com/',
    'github': 'https://github.com/', 'جيت هاب': 'https://github.com/',
    'جيتهاب': 'https://github.com/', 'جيت هب': 'https://github.com/', 'الجيت هاب': 'https://github.com/',
    'whatsapp': 'https://web.whatsapp.com/', 'whatsapp web': 'https://web.whatsapp.com/',
    'واتساب': 'https://web.whatsapp.com/', 'واتساب ويب': 'https://web.whatsapp.com/',
    'واتس اب': 'https://web.whatsapp.com/', 'واتس اب ويب': 'https://web.whatsapp.com/',
    'google': 'https://www.google.com/', 'جوجل': 'https://www.google.com/', 'غوغل': 'https://www.google.com/',
    'youtube': 'https://www.youtube.com/', 'يوتيوب': 'https://www.youtube.com/',
    'gmail': 'https://mail.google.com/', 'جيميل': 'https://mail.google.com/',
}
_BROWSER = r'(?:المتصفح|متصفح|البراوزر|براوزر|browser|browser window|edge|ايدج|ايج|chrome|كروم|جوجل كروم|google chrome|microsoft edge)'
_COMPOUND = r'\b(?:ثم|وبعدين|وبعدها|بعدين|وانشر|انشر|شير|شارك|احذف|اضغط|ارفع|حمل|نز[ّل]+|وانقل|انقل|انسخ|واستخرج|استخرج|فك|انشي|انشئ|غير اسم|and|then|publish|share|upload|download|delete|copy|move|rename|extract|click)\b'

_DESKTOP_UNZIP = re.compile(
    r'(?:(?:افرد(?: ?لي|ي)?|فك(?: ?لي|ي)?(?: ضغط)?|استخرج(?:لي|ي)?|unzip|extract) (.+?) |'
    r'(?:افرده|افرد ليه|فكه|فكيه) )'
    r'(?:على|ع|الى|في|to|onto) (?:الديسكتوب|سطح المكتب|(?:the )?desktop)'
)

_SHOPPING_SEARCH = re.compile(
    r'(?:(?:دور|فتش)(?:لي| لي)? (?:على|ع) (?:سعر|اسعار|عروض)|'
    r'ابحث(?:لي| لي)? عن (?:سعر|اسعار|عروض)|'
    r'قارن(?:لي| لي)? (?:سعر|اسعار|الاسعار)|'
    r'(?:(?:شوفلي|احكيلي) )?(?:قديش|اديش) سعر|'
    r'بكم ابيع|بكم ممكن ابيع|كم سعر بيع|'
    r'check prices for|compare prices for|find deals for|resale price for) (.+)',
    re.I,
)
_COLLOQUIAL_WEB_SEARCH = re.compile(
    r'(?:دور|فتش)(?:لي| لي|ي)? (?:عال|ع ال|على ال|بال|في ال)(?:نت|[اأإآ]نترني?ت|ويب)'
    r'(?: عن| على| ع)? (.+)',
    re.I,
)
_SHOPPING_FOLLOW_ON = re.compile(
    r'\b(?:وبعدها|(?:و)?(?:اشتري|اشتر|اشتريلي|اطلب|اطلبلي|ادفع|احجز|بيع)(?:ه|ها|هم)?|'
    r'checkout|buy|order|pay|reserve|sell)\b'
)
_CURRENT_PAGE = (
    r'(?:الصفح[هة] (?:الحالي[هة]|المفتوح[هة]|اللي (?:فاتح[هة]|مفتوح[هة]|قدامي|قدامك))'
    r'|هالصفح[هة]|(?:هاي|هي) الصفح[هة])'
)
_PAGE_READER = r'(?:اقر[اي](?:لي| لي)?|اعرض|ورجيني|فرجيني)'
_READ_PAGE = re.compile(
    rf'{_PAGE_READER} (?:محتوى )?{_CURRENT_PAGE}'
    rf'|(?:(?:{_PAGE_READER} |احكيلي )?(?:شو|ايش)|{_PAGE_READER} اللي)'
    rf' مكتوب (?:ب ?|ع ?|في |على ){_CURRENT_PAGE}'
    r'|(?:read|show) (?:the )?current page'
)


_INVENTORY_LOCATION = r'(?:على |ع ?)(?:اللابتوب|الكمبيوتر|الويندوز)'
_INVENTORY_TIME = r'(?:هسه|هسا|هلا|هلق|هلقيت|حاليا)'
_INVENTORY_WHERE_WHEN = (
    rf'(?: {_INVENTORY_TIME}(?: {_INVENTORY_LOCATION})?| {_INVENTORY_LOCATION}(?: {_INVENTORY_TIME})?)?'
)
_INVENTORY_SHOW = r'(?:اعرض|ت?ورجيني|ت?فرجيني|شوفلي|احكيلي)'
_INVENTORY_QUESTION = r'(?:شو|ايش)'
_INVENTORY_LIST_REQUEST = (
    r'(?:(?:بتقدر(?:ي)?|فيك) )?'
    r'(?:تعطيني|اعطيني|تطلعلي|طلعلي|تورجيني|ورجيني) (?:قائمة|قائمه|ليستة|ليسته) (?:ب ?ال|ل ال|لل|ال)'
)
_OPEN_WINDOWS = r'(?:فاتحه|فاتحة|مفتوحه|مفتوحة)'
_INSTALLED_APPS = r'(?:مثبته|مثبتة|منزله|منزلة|مسطبه|مسطبة|منصبه|منصبة)'
_WINDOW_INVENTORY = re.compile(
    rf'{_INVENTORY_SHOW} (?:النوافذ|البرامج {_OPEN_WINDOWS}){_INVENTORY_WHERE_WHEN}'
    rf'|{_INVENTORY_LIST_REQUEST}نوافذ (?:اللي )?{_OPEN_WINDOWS}{_INVENTORY_WHERE_WHEN}'
    rf'|(?:{_INVENTORY_SHOW} )?{_INVENTORY_QUESTION} النوافذ (?:اللي )?{_OPEN_WINDOWS}{_INVENTORY_WHERE_WHEN}'
    rf'|{_INVENTORY_SHOW} النوافذ اللي {_OPEN_WINDOWS}{_INVENTORY_WHERE_WHEN}'
    rf'|{_INVENTORY_QUESTION} (?:فاتح|مفتوح) (?:{_INVENTORY_TIME} {_INVENTORY_LOCATION}|{_INVENTORY_LOCATION}(?: {_INVENTORY_TIME})?)'
    r'|(?:list|show) (?:windows|open windows)'
)
_APPLICATION_INVENTORY = re.compile(
    rf'(?:{_INVENTORY_SHOW}(?: {_INVENTORY_QUESTION})?|{_INVENTORY_QUESTION}) البرامج ال{_INSTALLED_APPS}'
    rf'(?: {_INVENTORY_LOCATION})?'
    rf'(?:[،,]? حتى لو (?:مش {_OPEN_WINDOWS}))?'
    rf'|{_INVENTORY_LIST_REQUEST}برامج (?:ال|اللي ){_INSTALLED_APPS}{_INVENTORY_WHERE_WHEN}'
    rf'|(?:{_INVENTORY_SHOW} )?{_INVENTORY_QUESTION} البرامج اللي {_INSTALLED_APPS}{_INVENTORY_WHERE_WHEN}'
    rf'|(?:{_INVENTORY_SHOW} )?{_INVENTORY_QUESTION} (?:في|عندي) برامج {_INSTALLED_APPS}'
    rf'(?: {_INVENTORY_LOCATION})?'
    r'|(?:list|show) (?:installed (?:applications|apps|programs))'
)
INVENTORY_LABELS = {
    'list_windows': 'النوافذ المفتوحة',
    'list_applications': 'اختصارات البرامج من قائمة ابدأ',
    'observe_desktop': 'عدد عناصر الواجهة الظاهرة في النافذة النشطة (دون عرض الأسماء)',
    'list_browser_tabs': 'عناوين تبويبات المتصفح الحالية',
    'list_files': 'أسماء الملفات والمجلدات في جذر مجلد المشاركة',
}
INVENTORY_MAX_STEPS = 8
_INVENTORY_SEPARATOR = re.compile(r'(?:\s+|\s*[،,]\s*)(?:ثم|وبعدين|وبعدها|ومن بعدين|ومن بعدها|and then)\s+')


def inventory_plan(text):
    raw = _command_words(str(text).removeprefix('/computer '))
    if explicit_example_only(raw) or _declines_action(raw):
        return ()
    return _inventory_steps(normalized_command(raw).strip(' .،!؟?'))


def _inventory_steps(value):
    parts = _INVENTORY_SEPARATOR.split(value, maxsplit=INVENTORY_MAX_STEPS)
    if len(parts) > INVENTORY_MAX_STEPS:
        return ()
    tasks = tuple(_inventory_task(part.strip(' .،!؟?')) for part in parts)
    if any(task is None for task in tasks):
        return ()
    return tuple(task[0] for task in tasks)


def _inventory_task(value):
    if _WINDOW_INVENTORY.fullmatch(value):
        return ('list_windows', {})
    if _APPLICATION_INVENTORY.fullmatch(value):
        return ('list_applications', {})
    return None


_FOCUS_WINDOW = r'(?:رجعني على|بدل الى|انتقل الى|switch to|focus) (?:نافذه |نافذة |window )?(.+)'


def _web_address(target):
    """Accept only a host the owner actually supplied; never append a TLD."""
    if not target or re.search(r'\s|[\\\x00-\x1f]', target) or '://' in target:
        return None
    try:
        parsed = urlsplit('https://' + target)
        if not parsed.hostname or parsed.username is not None or parsed.password is not None:
            return None
        host = parsed.hostname
        port = parsed.port
        if port is not None and not 1 <= port <= 65535:
            return None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            host = host.encode('idna').decode('ascii').lower()
            labels = host.rstrip('.').split('.')
            if len(host) > 253 or len(labels) < 2 or not all(
                    re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label) for label in labels):
                return None
            if not (re.fullmatch(r'[a-z]{2,63}', labels[-1]) or labels[-1].startswith('xn--')):
                return None
            authority = host
        else:
            authority = '[' + str(address) + ']' if address.version == 6 else str(address)
        if port is not None:
            authority += ':' + str(port)
        return urlunsplit(('https', authority, parsed.path or '/', parsed.query, parsed.fragment))
    except (ValueError, UnicodeError):
        return None


def _navigation_target(target, location):
    """Remove navigation wording while preserving the supplied target text."""
    target = re.sub(r'^(?:على\s+)?(?:صفحة|صفحه|موقع|الصفحه|الصفحة|website|page|site|url|الرابط)\s+', '', target, flags=re.I)
    target = re.sub(r'^' + _BROWSER + r'(?: على ' + location + r')?(?: (?:وفوت|وادخل|وافتح|فوت|ادخل|افتح))?(?: على)?\s+', '', target, flags=re.I)
    target = re.sub(r'\s+(?:على|في|باستخدام|in|using)\s+' + _BROWSER + r'$', '', target, flags=re.I)
    target = re.sub(r'\s+على ' + location + r'$', '', target, flags=re.I)
    return re.sub(r'^(?:صفحة|صفحه|موقع|الصفحه|الصفحة|website|page|site|url|الرابط)\s+', '', target, flags=re.I)


def _command_words(text):
    """Accept common courtesy words without altering the literal object or URL."""
    command = str(text).strip()
    command = re.sub(r'^(?:من فضلك|لو سمحت|إذا سمحت|اذا سمحت|ممكن|please)[ ،,]+', '', command, flags=re.I)
    command = re.sub(r'[ ،,]+(?:لو سمحت|من فضلك|إذا سمحت|اذا سمحت|please)[.!؟?]*$', '', command, flags=re.I)
    command = re.sub(r'^(?:ودّ?يني|وصّ?لني) (?:على|ع)(?=\s)', 'افتح', command)
    verbs = {'تفتح': 'افتح', 'تقرا': 'اقرا', 'تقرأ': 'اقرأ', 'تبحث': 'ابحث', 'تشغل': 'شغل', 'تفك': 'فك'}
    return re.sub(r'^(تفتح|تقرا|تقرأ|تبحث|تشغل|تفك)(?=\s|لي\s)', lambda match: verbs[match[0]], command)


def _declines_action(command):
    return bool(re.match(r'^(?:لا|ما|مش|don.t|do not)\b', normalized_command(command)))


def is_desktop_request(text):
    if explicit_example_only(text):
        return False
    command = _command_words(text)
    if _declines_action(command):
        return False
    value = normalized_command(command)
    standalone = value.strip(' .،!؟?')
    if (_inventory_steps(standalone) or _SHOPPING_SEARCH.fullmatch(standalone)
            or _READ_PAGE.fullmatch(standalone) or _COLLOQUIAL_WEB_SEARCH.fullmatch(standalone)):
        return True
    if value.startswith('/computer ') or re.fullmatch(_FOCUS_WINDOW, value) or _DESKTOP_UNZIP.fullmatch(value.strip(' .،!؟?')):
        return True
    if re.match(r'^(اشرح|كيف|ما هي|ما هو|هل|ليش|لماذا|شو يعني|ايش يعني|سؤال للتوضيح فقط|what is|how to|can you explain|why)\b', value):
        return False
    # Natural follow-ups need the approved-task context and a fresh UI read;
    # route them to planning without guessing which page/window is meant.
    if re.search(r'\b(?:اغلق|اقفل|سكر)(?:ها|ه|هم|هن)\b|\b(?:ارجع|رجعني)\s+(?:له|لها|لهم)\b', value):
        return True
    # Spoken Arabic often addresses the assistant as a woman and refers to a
    # file by pronoun: "فكيه وارفعيه". Keep the whole task for planning.
    if re.search(r'\b(?:فكي(?:ه|ها|هم)?|استخرجي(?:ه|ها|هم)?|انسخي(?:ه|ها|هم)?|انقلي(?:ه|ها|هم)?)\b', value):
        return True
    return bool(re.search(r'افتح|فوت|ادخل|دخلي|شغل|روح(?:ي)? على|\b(?:اغلق|اغلاق|سكرلي|سكر|تسكر|اقفل|اطلع|اخرج|قفل|صغر|كبر|رجع|انسخ|استخرج|انشئ|انشي)\b|(?:فك|غير اسم|اعد تسمية).*?(?:ضغط|ملف|مجلد)|(?:اعمل|سوي|جهز)(?:لي)? (?:مجلد|فولدر|ملف)|تبويب|نافذ|انقل|نقل|ملفات|نزل|واتساب|واتس|whatsapp|متصفح|براوزر|سطح المكتب|الكمبيوتر|ابحث|سيرش|بحث.*(?:نت|انترنت)|حمل.*(?:ملف|صور)|download|browser|computer|\b(?:open|search|close|minimize|maximize|switch|copy|move|rename|extract|unzip|start|launch)\b|\bcreate (?:a |the )?folder\b', value))


def direct_task(text):
    raw = _command_words(str(text).removeprefix('/computer '))
    if explicit_example_only(raw) or _declines_action(raw):
        return None
    value = normalized_command(raw).strip(' .،!؟?')
    inventory = _inventory_task(value)
    if inventory:
        return inventory
    if _READ_PAGE.fullmatch(value):
        return ('read_web_page', {})
    shopping = _SHOPPING_SEARCH.fullmatch(value)
    if shopping and not (re.search(_COMPOUND, shopping[1]) or _SHOPPING_FOLLOW_ON.search(shopping[1])):
        # Preserve model numbers and user spelling in the search.
        original = _SHOPPING_SEARCH.fullmatch(raw.translate(str.maketrans('أإآٱ', 'اااا')).strip(' .،!؟?'))
        product = raw.strip(' .،!؟?')[original.start(1):] if original else shopping[1]
        if len(product) <= 250:
            resale = value.startswith(('بكم ابيع', 'بكم ممكن ابيع', 'كم سعر بيع', 'resale price for'))
            query = product + (' أسعار بيع مستعمل' if resale else ' أسعار')
            return ('shop_search', {'url': 'https://www.google.com/search?q=' + quote(query)})
    unzip = _DESKTOP_UNZIP.fullmatch(value)
    if unzip and unzip[1] is None:
        return ('unzip_on_desktop', {'archive': ''})
    if unzip and not re.search(_COMPOUND, unzip[1]):
        source = re.fullmatch(r'(?:هالملف|هالزيب|الملف|هذا الملف|هاد الملف|هاي الملف|اخر ملف|اخر ملف بعثته|this file|the (?:file|archive)|(?:the )?last (?:file|zip))(?: (?:المضغوط|مضغوط|zip))?', unzip[1])
        if source or unzip[1].endswith('.zip'):
            return ('unzip_on_desktop', {'archive': '' if source else unzip[1]})
    focus = re.fullmatch(_FOCUS_WINDOW, value)
    if focus and not re.search(_COMPOUND, focus[1]):
        return ('focus_window', {'target': focus[1]})
    opening = r'(?:افتح(?:لي|ي(?:لي)?)?|فوت(?:لي|ي(?:لي)?)?(?: على)?|ادخل(?:ي)?(?: على)?|دخلي(?:ني)?(?: على)?|شغل(?:لي|ي(?:لي)?)?|روح(?:ي)? على|open|launch)'
    application = re.fullmatch(opening + r' (?:برنامج|تطبيق|(?:the )?app(?:lication)?) (.+)', value)
    if application and not re.search(_COMPOUND, application[1]):
        return ('open_named_application', {'target': application[1]})
    closing = r'(?:اغلق|سكر(?:لي)?|اقفل|اخرج من|اطلع من|close)'
    if re.fullmatch(closing + r' (?:هذا |هاي |الـ)?(?:التبويب|الصفحه|الصفحة|التبويب الحالي|الصفحه الحاليه|الصفحة الحالية|current tab|this tab)', value):
        return ('browser_action', {'action': 'close_tab'})
    if re.fullmatch(closing + r' (?:النافذه|النافذة|النافذه الحاليه|النافذة الحالية|هذا البرنامج|current window|this window)', value):
        return ('active_window', {'action': 'close'})
    if re.fullmatch(r'(?:صغر|صغرلي|minimize) (?:النافذه|النافذة|النافذه الحاليه|current window)', value):
        return ('active_window', {'action': 'minimize'})
    if re.fullmatch(r'(?:كبر|كبرلي|maximize) (?:النافذه|النافذة|النافذه الحاليه|current window)', value):
        return ('active_window', {'action': 'maximize'})
    if re.fullmatch(opening + r' (?:تبويب جديد|صفحه جديده|صفحة جديدة|new tab)', value):
        return ('browser_action', {'action': 'new_tab'})
    # Preserve the exact original URL; normalization is for intent only.
    url = re.search(r'https?://\S+', raw, re.I)
    if url and re.fullmatch(opening + r'\s+(?:(?:الرابط|صفحة|الصفحة|صفحه|page|url)\s+)?https?://\S+', value):
        return ('open_url', {'url': url.group(0)})
    # A requested search is general, not a table of supported site names. Keep
    # the owner's query intact; further executable clauses stay with planning.
    colloquial_search = _COLLOQUIAL_WEB_SEARCH.fullmatch(value)
    search = colloquial_search or re.fullmatch(r'(?:ابحث(?:لي)?(?: في (?:النت|الانترنت))?(?: عن)?|اعمل(?:لي)? (?:بحث|سيرش)(?: عن)?|search(?: the web)?(?: for)?|web search(?: for)?|look up)\s+(.+)', value)
    if search and not re.search(r'\b(?:ثم|وبعدين|وبعدها|بعدين|and then|then|و(?:افتح|افتحي|ارفع|ارفعي|انشر|انشري|احذف|احذفي|انسخ|انسخي|انقل|انقلي|اضغط|اضغطي|حمل|حملي|نزّل|نزل|فك|فكي|استخرج|استخرجي|اشتري|ادفع)\w*)\b', search[1]):
        if colloquial_search:
            original_search = _COLLOQUIAL_WEB_SEARCH.fullmatch(raw.strip(' .،!؟?'))
        else:
            original_search = re.fullmatch(r'(?:[اأإآ]بحث(?:لي)?(?: في (?:النت|الانترنت))?(?: عن)?|[اأإآ]عمل(?:لي)? (?:بحث|سيرش)(?: عن)?|search(?: the web)?(?: for)?|web search(?: for)?|look up)\s+(.+)', raw, re.I)
        query = original_search[1] if original_search else search[1]
        return ('open_url', {'url': 'https://www.google.com/search?q=' + quote(query), 'search': True})
    target = re.fullmatch(opening + r'\s+(.+)', value)
    if not target:
        return None
    location = r'(?:الديسكتوب|سطح المكتب|الكمبيوتر|الكمبيوتر المكتبي)'
    raw_opening = opening.replace('افتح', '[اأإآ]فتح').replace('ادخل', '[اأإآ]دخل')
    original = re.fullmatch(raw_opening + r'\s+(.+)', raw, re.I)
    original_target = _navigation_target(original[1], location) if original else _navigation_target(target[1], location)
    address = _web_address(original_target)
    if address:
        return ('open_url', {'url': address})
    if re.search(_COMPOUND, target[1]):
        return None
    target = ' '.join(target[1].replace('،', ' ').replace(',', ' ').split())
    if re.fullmatch(_BROWSER + r'(?: على ' + location + r')?', target):
        return ('open_url', {'url': 'https://www.google.com/'})
    # Plain navigation must not depend on Groq or readable accessibility labels.
    # Browser wording describes where to open the site; it does not pick a
    # different browser executable or pretend the app controls that profile.
    target = _navigation_target(target, location)
    if target in _SITES:
        return ('open_url', {'url': _SITES[target]})
    # A named Facebook page opens a real search; it is not a verified page URL.
    page_pattern = r'(.+?) (?:على|في) (?:الفيسبوك|فيسبوك|الفيس بوك|فيس بوك|facebook)'
    page = re.fullmatch(page_pattern, target)
    if page and not re.search(r'جروب|مجموع|group', page[1]):
        original_page = re.fullmatch(page_pattern, original_target.strip(' .،!؟?'), re.I)
        name = original_page[1] if original_page else page[1]
        return ('open_url', {'url': 'https://www.facebook.com/search/pages/?q=' + quote(name), 'search': True})
    # A bare page name is a real web search, never an invented domain.
    query = re.fullmatch(opening + r' (?:صفحة|صفحه|موقع|page|website|site)\s+(?:اسمها\s+)?(.+)', value)
    if query and not re.search(r'فيسبوك|facebook|جروب|group', query[1]):
        return ('open_url', {'url': 'https://www.google.com/search?q=' + quote(re.sub(r'^اسمها\s+', '', original_target)), 'search': True})
    return None
