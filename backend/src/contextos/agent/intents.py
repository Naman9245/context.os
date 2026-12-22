"""Understand everyday commands without the LLM.

"open spotify", "play lofi on youtube", "what's due this week?" should work
instantly, offline, and without spending free-tier quota. Anything these
rules do not recognise goes to the LLM (agent/chat.py).
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from contextos.agent.apps import APPS, ENGINE_ALIASES, SITES


@dataclass
class Intent:
    name: str
    args: dict[str, str] = field(default_factory=dict)


# "hi kubo" -> "hi": the name goes, the greeting stays. The old name, Khushi,
# still works: people say it out of habit. The rest are Kubo as Chrome's recogniser
# writes it; "cuba" and "cube" are words too, so they count only after a hello.
_NAME = r"(?:kubo|khushi|kub[au]s?|kupo|koobo|cubo|qubo)"
_GREETING_NAME = re.compile(
    rf"^(hey|hi|hello|ok|okay|yo)[,!.]?\s+(?:{_NAME}|cub[ae])\b[,!.]?", re.I)
# Politeness and filler that never changes what is being asked.
_FILLER = [re.compile(p, re.I) for p in [
    rf"^{_NAME}\b[,!.]?\s*",
    # "hey, open spotify" -> "open spotify", but a lone "hi" stays a greeting.
    r"^(hey|hi|hello|ok|okay|yo|good (?:morning|afternoon|evening))[,!.?]?\s+(?=\S)",
    r"^(can|could|would|will)\s+you\s+((please|like|just|kindly)\s+)*", r"^(please|just|kindly)\s+",
    r"^(i\s+want\s+you\s+to|i\s+need\s+you\s+to)\s+",
    r"\s+(please|pls|plz)$", r"\s+for\s+me$", rf",?\s+{_NAME}$",
]]
_ENGINES = "|".join(sorted(ENGINE_ALIASES, key=len, reverse=True))
_IN_BROWSER = r"(?:\s+(?:in|on|using)\s+(?:google\s+)?(?:chrome|the\s+browser|browser|firefox))?"

_WORK = r"(?:assignments?|tasks?|deadlines?|homework|submissions?|work|things?|to-?dos?)"
_WHEN = r"(?P<when>to ?day|to ?morrow|this week|next week|overdue|soon)"
# A question about a deadline is never a new task. English puts its question word
# first, Hinglish anywhere: "which lab is due friday", "DAA assignment kab due hai".
# "IS" in capitals is a subject (Information Security), not a question.
_ASKS = (r"(?:what|which|when|who|whose|why|where|how|(?!(?-i:IS)\b)is|are|was|were|does|did|has|any|"
         r"anything|list|(?:am|do|have|can|could|will|would|should) (?:i|we|you)|"
         r"(?:tell|show|give) (?:me|us))\b|"
         r".*\b(?:kya|kab|kaun\w*|kitn[aei]|kahan|kyu+n?|kyon)\b|.*\bdue (?:hai|hain|he|tha|thi|hoga|hogi)\b")
_STATEMENT = re.compile(rf"^(?!{_ASKS})(?:i have )?(?:an? )?(?P<q>.+? (?:is )?due .+)$", re.I)

# Hinglish puts the verb last. These are F2's own commands; F6 adds the other verbs. The
# spellings are the ones people type and the ones Whisper writes ("lagau", "bhajao", "kar
# na", "pay" for "pe", "kail" for "kal").
_NAMES = "|".join(re.escape(n) for n in sorted(
    {a for app in APPS for a in app.aliases} | set(SITES), key=len, reverse=True))
_PE = r"(?:pe|pay|par|pr|mein|me)"
_KARO = r"(?:karo|kar ?do|kar ?dena|kar ?na)"
_KHOLO = (r"(?:k(?:h?o|au|aw|ou) ?l(?:o|ao)|khol ?do|khol ?dena|khol ?na|"
          rf"(?:open|start|chalu) {_KARO})")
_CHALAO = rf"(?:chala[ou]|chala ?do|chala ?dena|bh?aja[ouv]|baja ?do|baja ?dena|play {_KARO})"
_LAGAO = r"(?:laga[ou]|laga ?do|laga ?dena)"  # also "alarm lagao": music only with a player named
_PLAYER = r"(?P<where>you ?tube|yt|spotify)"
_NA = r"(?: (?:na+|ha+n?|yaa?r|bhai))?"  # "kholo na": only after a command, "play Mera Yaar" is a song
_DO_IT = re.compile(rf" (?:{_KHOLO}|{_CHALAO}|{_LAGAO}),?{_NA}$", re.I)  # how such a command ends
_KAB_HAI = {"today": r"aa?j", "tomorrow": r"[kcg](?:a|ai|u)ll?|khol",
            "this week": r"is+ ?(?:haft[aei]|week)", "next week": r"agl[ei] ?(?:haft[aei]|week)"}
_KAB = "|".join(_KAB_HAI.values())


def clean(text: str) -> str:
    """Drop politeness and filler. Keeps the user's casing, so "DBMS" stays "DBMS"."""
    t = re.sub(r"[?!.,\s]+$", "", text.strip())
    t = _GREETING_NAME.sub(r"\1", t).strip()
    for _ in range(2):  # fillers can be stacked: "hey kubo, can you please ..."
        for pattern in _FILLER:
            t = pattern.sub("", t).strip()
    return re.sub(r"\s+", " ", t)


# Small talk, answered at once by agent/smalltalk.py. A message counts only when it is
# nothing but small talk, so "hello, open Spotify" is still a command. Matched without
# punctuation: "Hello. Hi!" is one hello.
_PAL = (rf"(?:{_NAME}|there|again|everyone|ji|yaa?r|bhai|bro|man|dude|buddy|dost|friend|sir|"
        r"ma'?am|today|now|please)")
_SO = r"(?:so|and|aur|toh?|arr?e+y?|oye?|ac+ha+|haa?n)"
_HELLO = (r"(?:h+i+|he+y+|hell+o+|helo+|hlo+|hola|yo+|namaste+|namaskaa?r|salaa?m|gm|"
          r"(?:a )?(?:very )?good ?(?:morning|afternoon|evening)|नमस्ते|नमस्कार|हैलो|हेलो|हलो|हाय)")
_IS = r"(?:hai|hain?|he|h)"
_HAAL = (rf"(?:tum |aap |tu )?kais[aei] (?:ho|{_IS})(?: (?:tum|aap|tu))?|"
         rf"(?:tumhara |aapka |tera )?(?:kya )?haa?l(?: chaa?l)?(?: kya)?(?: {_IS})?"
         rf"(?: (?:tumhara|aapka|tera))?|kya chal (?:raha|rha|ra) {_IS}|"
         rf"sab (?:bad?hiya|theek|thik|mast|changa)(?: {_IS})?|(?:तुम |आप )?कैसे (?:हो|हैं)|क्या हाल है")


def _only(pattern: str) -> re.Pattern[str]:
    """The whole message is this, give or take an "aur", a "bhai" or Kubo's name."""
    return re.compile(rf"^(?:(?:{_PAL}|{_SO}) )*(?:{pattern})(?: {_PAL})*$", re.I)


SMALL_TALK: list[tuple[str, re.Pattern[str]]] = [
    ("greet", _only(rf"{_HELLO}(?: (?:{_HELLO}|{_PAL}))*")),
    ("how_are_you", _only(
        r"(?:how(?: are|'re| r) (?:you|u|ya)(?: (?:doing|feeling|going))?|"
        r"how(?:'?s| is) (?:it going|everything(?: going)?|life(?: going)?|"
        rf"your day(?: (?:going|been))?)|how have you been|how do you do|{_HAAL})")),
    ("whats_up", _only(
        r"(?:what(?:'?s| is) (?:up|happening|going on)|w[ha]+s+u+p+|sup|what are you "
        r"(?:doing|up to)|(?:tum |aap )?kya kar (?:rahe|rahi|raha) ho)")),
    ("thanks", _only(
        r"(?:many )?(?:thanks?|thank (?:you|u)|thx|ty|tysm|shukriya|dhanya?vaa?d|dhanya?waa?d|"
        r"धन्यवाद|शुक्रिया)(?: (?:a lot|so much|very much|a ton))?(?: for (?:that|the help|helping))?")),
    ("good_night", _only(r"good ?night|gn|shubh ratri|(?:i'?m |i am )?(?:going|off) to (?:bed|sleep)|"
                         r"शुभ रात्रि")),
    ("bye", _only(
        r"(?:chalo )?(?:bye+(?: bye+)?|good ?bye|tata|alvida|ttyl|(?:i'?ll )?(?:see|talk to|catch) "
        r"(?:you|ya|u)(?: (?:later|soon|tomorrow|around))?|(?:phir|fir|kal) milte "
        rf"{_IS}|that(?:'?s| is) all(?: for (?:now|today))?|बाय|अलविदा)")),
    ("you_there", _only(
        r"(?:(?:are |r )?(?:you|u) (?:still )?(?:there|here|listening|awake|alive|working)|"
        r"(?:(?:can|do) you )?hear me|sun (?:rahe|rahi|raha) ho(?: kya)?|"
        r"mic (?:check|test(?:ing)?)|test(?:ing)?(?: (?:one|1|mic|test(?:ing)?))*)")),
    ("praise", _only(
        r"(?:good|great|nice|amazing|awesome) (?:job|work|one|boy|girl|bot|robot)|well done|shabash|"
        r"(?:you(?:'?re| are| r)|ur|u r) (?:(?:so|very|really|the|too) )?(?:good|great|nice|awesome|"
        r"amazing|cute|best|smart|cool|brilliant|sweet|helpful|funny)|(?:i )?love (?:you|u)")),
    ("who", _only(
        r"(?:who|what) are you|what(?:'?s| is) your name|introduce yourself|tell me about yourself|"
        r"(?:tum|aap|tu) kaun ho|kaun ho (?:tum|aap)|(?:tumhara|aapka|tera) naam kya "
        rf"{_IS}|(?:tum|aap) kya ho")),
    ("help", _only(
        r"help|what (?:all )?(?:can|do) you do|how do you work|commands|what are your features|"
        r"(?:tum |aap )?kya(?: kya)? kar sakt[ei] ho(?: tum)?")),
    ("briefing", _only(
        r"what(?:'?s| is) new|any(?:thing)? (?:new|updates?)|brief me|catch me up|"
        rf"(?:koi|kya) (?:naya|nayi khabar|updates?)(?: {_IS})?")),
]


# "Pawar. Hello.": a hello after one word that was heard wrong (Kubo's name, mostly).
_HEARD_HELLO = re.compile(rf"^\S+ {_HELLO}$", re.I)


RULES: list[tuple[str, re.Pattern[str]]] = [
    ("time", re.compile(
        r"^(?:what(?:'?s| is) the time|what time is it)(?: now)?$|"
        # "kitne baje hain", "time kya hua hai"
        rf"^(?:abhi )?(?:kitne baje|(?:time|samay) kya|kya (?:time|samay))"
        rf"(?: (?:hua|ho raha|ho gaya|ho rahe))?(?: {_IS})?$", re.I)),
    ("date", re.compile(
        r"^(?:what(?:'?s| is) the (?:date|day)|what (?:day|date) is (?:it|today))(?: today| now)?$|"
        # "aaj kya date hai", "aaj kaunsa din hai"
        rf"^(?:aaj )?(?:kya |kaun ?sa )?(?:date|din|tareekh|tarikh|day)(?: kya)? {_IS}(?: aaj)?$",
        re.I)),

    # "calculator kholo", "Spotify chalao", "DBMS ke notes khol do"
    ("open", re.compile(rf"^(?P<target>{_NAMES}) {_CHALAO}{_NA}$", re.I)),
    ("open", re.compile(rf"^(?P<target>.+?)(?: ko)? {_KHOLO}{_NA}$", re.I)),
    # "YouTube pe lofi chalao", "lofi beats Spotify pe lagao", "Arijit Singh ke gaane bajao"
    ("play", re.compile(
        rf"^{_PLAYER}(?: {_PE})? (?!{_PE}\b)(?P<q>.+?) (?:{_CHALAO}|{_LAGAO}){_NA}$", re.I)),
    ("play", re.compile(rf"^(?P<q>.+?) {_PLAYER} {_PE} (?:{_CHALAO}|{_LAGAO}){_NA}$", re.I)),
    ("play", re.compile(rf"^(?P<q>.+?) {_CHALAO}{_NA}$", re.I)),
    # "aaj kya due hai", "kal koi assignment due hai kya", "is hafte kya submit karna hai"
    ("list_tasks", re.compile(
        rf"^(?:(?P<when>{_KAB}) ?)?(?:(?:tak|ke liye|mujhe|mera|mere|meri) )*"
        rf"(?:kya(?: kya)?|kaun ?s[aei]|kitn[aei]|koi)(?: {_WORK}| kaam)? "
        r"(?:due|pending|baa?ki|(?:submit|jama) kar ?n[aei])(?: (?:hai|hain|he))?(?: kya)?"
        rf"{_NA}$", re.I)),
    ("list_tasks", re.compile(
        rf"^kya(?: kya)? (?:due|pending|baa?ki) (?:hai|hain|he) (?P<when>{_KAB}){_NA}$", re.I)),

    # "open it", "play the first one", "watch that video": whatever Kubo just showed.
    ("open_result", re.compile(r"^(?:open|play|start|show|watch|click|put on)(?: me)? (?:it|that|this|them|those|these|that one|this one|the (?:video|song|file|link|result|page)|(?:that|this) (?:video|song|file|link|result)|the (?:first|top|1st)(?: one| video| song| file| link| result)?|(?:first|top|1st) (?:one|video|song|file|link|result))(?: (?:that )?(?:you|u) (?:see|find|get|got))?(?: (?:in|on|from) (?:that|it|there|them|the (?:results?|page|list|search)))?(?: there)?(?: please)?$", re.I)),

    # play lofi / play arijit singh on spotify / play something nice in spotigfy.
    # `where` is any last word here; parse() keeps it only if it is (close to) a
    # service name, so "play songs in hindi" stays a query.
    ("play", re.compile(rf"^(?:play|put on|start playing|listen to)(?: me)? (?P<q>.+?)(?: (?P<prep>on|in|with|using|from) (?P<where>[a-z]+))?{_IN_BROWSER}$", re.I)),

    # search wikipedia for black holes / search on google cats
    ("search", re.compile(
        rf"^(?:search|look up|lookup)(?: me)?(?: (?:on|in))? (?P<where>{_ENGINES})(?: for| about)? "
        rf"(?P<q>.+?){_IN_BROWSER}$", re.I)),
    # search wikipeda for alan turing (a typo in the engine needs the "for")
    ("search", re.compile(rf"^(?:search|look up|lookup)(?: me)?(?: (?:on|in))? (?P<where>[a-z]+) (?P<prep>for|about) (?P<q>.+?){_IN_BROWSER}$", re.I)),
    # search black holes on wikipedia / search me this on google in chrome / hotels in goa
    ("search", re.compile(
        rf"^(?:search|look up|lookup|google)(?: me)?(?: for| about)? (?P<q>.+?)"
        rf"(?: (?P<prep>on|in|using) (?P<where>[a-z]+))?{_IN_BROWSER}$", re.I)),
    # wikipedia black holes / youtube lofi
    ("search", re.compile(rf"^(?P<where>{_ENGINES}) (?P<q>.+?){_IN_BROWSER}$", re.I)),
    # what is a black hole on wikipedia
    ("search", re.compile(rf"^(?P<q>(?:what|who) (?:is|are|was|were) .+?) on (?P<where>{_ENGINES})$", re.I)),
    # search black holes / google black holes
    ("search", re.compile(rf"^(?:search|look up|lookup|google)(?: me)?(?: for| about)? (?P<q>.+?){_IN_BROWSER}$", re.I)),

    ("organize", re.compile(
        r"^(?:organi[sz]e|sort|tidy(?: up)?|clean(?: up)?|scan)(?: (?:all|up))?(?: of)? (?:my |the )?"
        r"(?:files|downloads|download folder|pdfs|documents|notes|stuff|folder)(?: now)?$", re.I)),

    # what's due / which assignments are due tomorrow / do I have anything to submit today
    ("list_tasks", re.compile(
        rf"^(?:(?:tell|show) me (?:(?:my|the|all) )?{_WORK}|(?:(?:tell|show) me )?(?:"
        rf"(?:what|which|how many|how much)(?: {_WORK})?(?:'?s| is| are| do i have| have i got)?|"
        rf"(?:is |are |is there |are there |do i have |have i got )?(?:anything|any {_WORK})))"
        rf" (?:due|pending|left|to do|to submit)(?: {_WHEN})?{_NA}$", re.I)),
    ("list_tasks", re.compile(
        r"^(?:show |list |tell me |what are )?(?:my |the )?(?:assignments|deadlines|tasks|to-?dos?|"
        rf"homework|pending work)(?: (?:for |due )?{_WHEN})?$", re.I)),
    ("list_tasks", re.compile(r"^what(?:'?s| is) (?P<when>overdue|late)$", re.I)),
    # "due" as the laptop's ears hear it: "What do I have to this week?"
    ("list_tasks", re.compile(rf"^what(?:'?s| is| do i have) (?:do|to) {_WHEN}$", re.I)),

    ("complete_task", re.compile(
        r"^(?:i(?:'ve| have)? )?(?:finished|completed|done with|submitted|did) (?:the |my )?(?P<q>.+)$", re.I)),
    ("complete_task", re.compile(r"^mark (?:the |my )?(?P<q>.+?) (?:as )?(?:done|finished|complete|completed)$", re.I)),

    ("add_task", re.compile(r"^remind me to (?P<q>.+)$", re.I)),
    ("add_task", re.compile(r"^(?:add|create|new|save)(?: an?| new)?(?: assignment| task| deadline| reminder)?:? (?P<q>.+)$", re.I)),
    ("add_task", _STATEMENT),  # "DBMS record due friday", "I have a lab record due monday"

    ("find_files", re.compile(
        r"^(?:find|show|get|where (?:is|are))(?: me)? (?:my |the )?(?P<q>.+?)"
        r"(?: (?:files?|pdfs?|documents?))?$", re.I)),
    ("open", re.compile(r"^(?:open|launch|start|run|go to|take me to)(?: up)? (?:the )?(?P<target>.+?)(?: app)?$", re.I)),
]


PLAY_SERVICES = {"spotify": "spotify", "youtube": "youtube", "yt": "youtube"}


def fuzzy_service(word: str, known: dict[str, str]) -> str | None:
    """'spotigfy' -> 'spotify', 'wikipeda' -> 'wikipedia'; None if it is no service."""
    w = word.lower().strip()
    if w in known:
        return known[w]
    # Fuzzy only on real names (not "yt"), so short ordinary words never match.
    close = difflib.get_close_matches(w, [k for k in known if len(k) >= 4], n=1, cutoff=0.75)
    return known[close[0]] if close else None


def _resolve_where(name: str, args: dict[str, str]) -> None:
    """Keep `where` only if it names a service; otherwise it was part of the query."""
    where, prep = args.pop("where", None), args.pop("prep", None)
    if where is None:
        return
    service = fuzzy_service(where, PLAY_SERVICES if name == "play" else ENGINE_ALIASES)
    if service:
        args["where"] = service
    elif prep in ("for", "about"):  # "search hotels for kids": the first word was query
        args["q"] = f"{where} {prep} {args['q']}"
    else:
        args["q"] = f"{args['q']} {prep} {where}"


def small_talk(text: str) -> str | None:
    """The kind of small talk this is, when it is nothing else."""
    for said in (text, clean(text)):  # "hi there" as it is, "ok, thanks" without the "ok"
        plain = re.sub(r"[\s,.!?…;:-]+", " ", said).strip()
        for name, pattern in SMALL_TALK:
            if pattern.match(plain):
                return name
    return None


def parse(text: str) -> Intent | None:
    kind = small_talk(text)
    if kind is not None:
        return Intent(kind)
    t = clean(text)
    if not t:
        return None
    if _DO_IT.search(t):  # the laptop's ears write such a command as a list: "Calculator, kholo."
        t = re.sub(r"\s*,\s*", " ", t)
    asked = text.rstrip().endswith("?")
    for name, pattern in RULES:
        if pattern is _STATEMENT and asked:  # "DBMS due friday?" wants an answer, not a task
            continue
        m = pattern.match(t)
        if m:
            args = {k: v for k, v in m.groupdict().items() if v}
            if name in ("play", "search"):
                _resolve_where(name, args)
            if "when" in args:  # "aaj" and "to day" -> "today"
                when = re.sub(r"^to (?=day|morrow)", "to", args["when"], flags=re.I)
                args["when"] = next((english for english, hinglish in _KAB_HAI.items()
                                     if re.fullmatch(hinglish, when, re.I)), when)
            return Intent(name, args)
    if _HEARD_HELLO.match(re.sub(r"[\s,.!?]+", " ", t).strip()):
        return Intent("greet")
    return None


# Words a correction like "no, not on youtube - I want it on spotify" is made of.
_CORRECTION_FILLER = {
    "no", "not", "nope", "nah", "on", "in", "with", "using", "i", "want", "wanted", "it", "to",
    "start", "play", "put", "said", "meant", "mean", "please", "instead", "the", "app", "there",
    "use", "do", "of", "need", "but", "rather", "can", "you", "could", "that", "this", "one",
    "actually", "open", "search", "it's", "its", "dont", "don't",
}
# Without one of these it is not a correction: "open spotify" just opens Spotify.
_CORRECTION_MARKERS = {"no", "not", "nope", "nah", "instead", "said", "meant", "mean", "want",
                       "wanted", "it", "rather", "actually", "dont", "don't"}


def correction_target(text: str) -> str | None:
    """The service a correction asks for: "not on youtube i want start in spotify" ->
    "spotify". None when the message says anything more than that."""
    words = re.findall(r"[a-z']+", clean(text).lower())
    if not words or len(words) > 12:
        return None
    wanted: list[str] = []
    for i, w in enumerate(words):
        service = fuzzy_service(w, ENGINE_ALIASES) if w not in _CORRECTION_FILLER else None
        if service:
            # "not on youtube" rejects YouTube; a leading "no," is just "no, I meant...".
            negated = any(x in ("not", "dont", "don't") for x in words[max(0, i - 2):i])
            if not negated:
                wanted.append(service)
        elif w not in _CORRECTION_FILLER:
            return None  # a new request, not a correction
    starts_like_one = words[0] in ("on", "in")
    if wanted and (starts_like_one or _CORRECTION_MARKERS & set(words)):
        return wanted[-1]
    return None


# "first open youtube and then search X and then open the first video": one step each.
_FIRST = re.compile(r"^\s*(?:first(?:ly)?|at first)\s*,?\s+", re.I)
_THEN = re.compile(r"\s*,?\s*\b(?:and then|then|and after that|after that|afterwards)\b\s*,?\s*",
                   re.I)
# "and" only starts a new step before a command word: "play tom and jerry" is one song.
_AND_COMMAND = re.compile(
    r"\s+and\s+(?=(?:open|launch|start|run|go to|search|look up|lookup|google|play|put on|"
    r"listen to|find|show|get|add|remind|mark|organi[sz]e|sort|scan|watch|click|tell)\b)", re.I)


def split_steps(text: str) -> list[str]:
    """The separate commands in one message, in order (just [text] if there is one)."""
    rest = _FIRST.sub("", text.strip())
    parts = [p for chunk in _THEN.split(rest) for p in _AND_COMMAND.split(chunk)]
    steps = [p.strip(" ,.") for p in parts if p.strip(" ,.")]
    return steps if len(steps) > 1 else [text]
