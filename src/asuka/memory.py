import datetime
import glob
import json
import os
import re
import shutil
import sys
from typing import IO, Any, Callable, Dict, List, Optional, Tuple

if sys.platform == 'win32':
    import msvcrt
else:
    import fcntl

from asuka import console
from asuka import mood_tags
from asuka.utils import logging_config as lc

logger = lc.configure_logger(__name__)

# Takes the prompt, the JSON schema the answer has to follow or None, and the most tokens to write
Chat = Callable[[str, Optional[Dict[str, Any]], int], str]

# A confused model can't rewrite the whole list in one go
MAX_FACT_CHANGES = 3
# After a long time away only the latest plans, the rest would crowd the prompt
MOST_FOLLOW_UPS = 3

FACTS_PROMPT = ("You keep a list of facts about the user, so you remember them later.\n\n"
                "Known facts:\n{facts}\n\nNew conversation:\n{conversation}\n\n"
                "First, in user_said, list every line the User said, in your own short words. Then, from those, write "
                "down every fact about the user and their life: people, pets, work, plans with their dates, likes and "
                "dislikes, things that happened to them. Even small details count, like progress on something or a "
                "dislike they mention in passing. Leave out what the user is only doing or feeling right then, like "
                "having a coffee, being tired or going to bed, the diary keeps those. Leave out their questions to Asuka "
                "and what they think of her too, those aren't about their life. Write each fact as one short "
                "sentence starting with 'The user', at most 20 words. "
                "Turn relative dates like 'next Friday', 'last week' or 'today' into the real date using the date of "
                "the conversation. "
                "Only use replaces when the new fact makes a known fact wrong or out of date, like a new job instead of "
                "the old one, and give its number. Write only what is true now, not the old fact with more added. "
                "A new detail about something known, like a pet having puppies, is a "
                "new fact and replaces nothing, so use null. "
                "When the User said a known fact is no longer true and nothing replaces it, put its number in "
                "no_longer_true with the User's own words that say so. Leave it empty when nothing stopped being true. "
                "Saying a known fact again doesn't make it untrue, it stays as it is. "
                "Don't repeat known facts that didn't change. Only use what the User said, Asuka jokes and makes things "
                "up, so nothing Asuka said is a fact.")
FACTS_SCHEMA = {
    'type': 'object',
    'properties': {
        # Writing out what was said first makes a small model skip fewer facts
        'user_said': {'type': 'array', 'items': {'type': 'string'}},
        'facts': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'fact': {'type': 'string'},
            'replaces': {'type': ['integer', 'null']}}, 'required': ['fact', 'replaces']}},
        # Without having to quote the user, it also drops facts nobody said anything about
        'no_longer_true': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'number': {'type': 'integer'},
            'user_words': {'type': 'string'}}, 'required': ['number', 'user_words']}},
    },
    'required': ['user_said', 'facts', 'no_longer_true'],
}
# The summary from before facts mixes what the user said with her jokes, often in one sentence
NOTES_PROMPT = ("You keep a list of facts about the user, so you remember them later. Before, you kept notes about the user "
                "instead, and now they get turned into facts.\n\nKnown facts:\n{facts}\n\nThe notes:\n{notes}\n\n"
                "Write down every fact about the user and their life from the notes: their name, people, pets, work, plans "
                "with their dates, likes and dislikes, things that happened to them. Write each fact as one short sentence "
                "starting with 'The user'. The notes also tell what you said back, calling you Asuka or the AI. You joke and "
                "make things up, so leave out everything you said, even when it's in the same sentence as a fact about the "
                "user. Don't repeat known facts.")
NOTES_SCHEMA = {
    'type': 'object',
    'properties': {'facts': {'type': 'array', 'items': {'type': 'string'}}},
    'required': ['facts'],
}
DIARY_PROMPT = ("You keep a diary of your conversations with the user, so you remember them later.\n\n"
                "What you know about the user:\n{facts}\n\n"
                "What you wrote about this day before: {earlier}\n\n"
                "The conversation:\n{conversation}\n\n"
                "Write the diary entry for this day in 1 to 4 short plain sentences, talking to yourself as 'you', "
                "like 'The user told you about their new job.' Say what the user did, said and talked about. "
                "Turn relative dates like 'next Friday' into the real date using the date of the conversation. "
                "Only write about the user and what they said. Leave out anything you said about yourself, your life "
                "or your day, you made all of that up. "
                "If you wrote about this day before, fold that in so the entry covers the whole day. "
                "No lists, headings or markdown, only the entry itself.")
LEAST_PROMPT = ("Here is your list of facts about the user:\n{facts}\n\n"
                "The list is too long and some facts have to go. List the numbers of the 10 facts that matter least to "
                "remember, least first. Their name, family, friends, pets, home, work, health and allergies matter most.")
LEAST_SCHEMA = {
    'type': 'object',
    # Otherwise it can repeat a number until it runs out of room
    'properties': {'matters_least': {'type': 'array', 'items': {'type': 'integer'}, 'maxItems': 10}},
    'required': ['matters_least'],
}
# Dropped last when trimming, forgetting their name or an allergy is the worst
PINNED = re.compile(r"\bname is\b|\bnames are\b|\bgoes by\b|nickname|\bbe called\b|allerg", re.I)
MERGE_DIARY_PROMPT = ("You keep a diary of your conversations with the user. Here are its oldest entries:\n{entries}\n\n"
                      "Write them as one shorter entry in at most 4 plain sentences. Keep what matters most about the "
                      "user: what happened to them, what they did and what you talked about, with real dates where "
                      "they matter. No lists, headings or markdown, only the entry itself.")


def tokens(text: str) -> int:
    # A bit high for English, and bytes since a token is fewer letters in Arabic or Chinese
    return len(text.encode()) // 4


def _empty() -> Dict[str, Any]:
    return {'facts': [], 'diary': [], 'messages': [], 'old_summary': ''}


def load(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return _empty()
    try:
        # PowerShell 5.1 puts a BOM in front
        with open(path, encoding='utf-8-sig') as file:
            history = json.load(file)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        logger.error(f'Failed to read chat history {path}: {e}')
        raise console.Failure(f'Failed to read chat history {path}', 'Fix it by hand, or rename it to start over')
    if isinstance(history, dict):
        # A hand edited file can be missing a part, that part starts out empty
        return {**_empty(), **history}
    # History from an older version, keep a copy of it before it gets converted. An earlier conversion may have left
    # a .bak with the only full copy of the history from before that, so it never gets written over
    backup, number = f'{path}.bak', 1
    while os.path.exists(backup):
        number += 1
        backup = f'{path}.bak{number}'
    shutil.copyfile(path, backup)
    converted = _empty()
    if isinstance(history, list):
        roles = {'human': 'user', 'ai': 'assistant'}
        converted['messages'] = [{'role': roles[message['type']], 'content': message['data']['content'], 'time': None}
                                 for message in history if message['type'] in roles]
    else:
        converted['messages'] = [{**message, 'time': None} for message in history['messages']]
        if history['summary']:
            converted['diary'] = [{'start': None, 'end': datetime.date.today().isoformat(), 'text': history['summary']}]
            converted['old_summary'] = history['summary']
    # Saved right away, otherwise every start until her first reply makes another .bak
    save(path, converted)
    return converted


def save(path: str, history: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp_path = f'{path}.tmp'
    with open(temp_path, 'w', encoding='utf-8') as file:
        json.dump(history, file, indent=4, ensure_ascii=False)
        # Without it a power cut can leave an empty file behind
        file.flush()
        os.fsync(file.fileno())
    os.replace(temp_path, path)


# Two copies on one chat would save over each other
def lock(path: str) -> Optional[IO[str]]:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    file = open(path, 'a')
    try:
        if sys.platform == 'win32':
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    # What a lock held by someone else raises, on Windows and on the rest
    except (PermissionError, BlockingIOError):
        file.close()
        return None
    return file


# Her memory of one session with the old copies of it, the path comes without .json
def forget(session: str) -> None:
    for ending in ('.json*', '.actions.json*', '.forget'):
        for path in glob.glob(glob.escape(session) + ending):
            os.remove(path)


def forget_if_asked(session: str) -> None:
    if os.path.exists(f'{session}.forget'):
        logger.info('Forgetting everything, as asked in the settings')
        forget(session)


# While she runs she would save it all again, so then it waits for her next start
def ask_to_forget(session: str) -> bool:
    session_lock = lock(f'{session}.lock')
    if not session_lock:
        open(f'{session}.forget', 'w').close()
        return False
    with session_lock:
        forget(session)
    return True


def day_name(date: str) -> str:
    day = datetime.date.fromisoformat(date)
    return f'{day:%A, %B} {day.day}, {day.year}'


def entry_dates(entry: Dict[str, Any]) -> str:
    end = datetime.date.fromisoformat(entry['end'])
    if entry['start'] is None:
        return f'Before {end:%B} {end.day}, {end.year}'
    start = datetime.date.fromisoformat(entry['start'])
    if start == end:
        return day_name(entry['start'])
    if (start.year, start.month) == (end.year, end.month):
        return f'{start:%B} {start.day} to {end.day}, {end.year}'
    if start.year == end.year:
        return f'{start:%B} {start.day} to {end:%B} {end.day}, {end.year}'
    return f'{start:%B} {start.day}, {start.year} to {end:%B} {end.day}, {end.year}'


def _later(gap: datetime.timedelta) -> str:
    hours = int(gap.total_seconds() // 3600)
    if hours < 2:
        return 'an hour later'
    if gap.days < 1:
        return f'{hours} hours later'
    if gap.days < 2:
        return 'the next day'
    if gap.days < 14:
        return f'{gap.days} days later'
    if gap.days < 56:
        return f'{gap.days // 7} weeks later'
    return f'{round(gap.days / 30)} months later'


def time_note(time: Optional[str], previous: Optional[str]) -> str:
    if not time:
        return ''
    at = datetime.datetime.fromisoformat(time)
    # Built by hand since %-I doesn't work on Windows
    clock = f"{at:%A} {at.hour % 12 or 12}:{at.minute:02d} {'AM' if at.hour < 12 else 'PM'}"
    if not previous:
        return f'[{clock}] '
    gap = at - datetime.datetime.fromisoformat(previous)
    # Also skips a gap that goes backwards, like after a clock change
    if gap < datetime.timedelta(hours=1):
        return ''
    return f'[{clock}, {_later(gap)}] '


def sensed_note(sensed: Dict[str, str]) -> str:
    return f"[{'. '.join(sensed.values())}] " if sensed else ''


# What she was last told about each thing she notices
def told(history: Dict[str, Any]) -> Dict[str, str]:
    found = {}
    for message in history['messages']:
        found.update(message.get('sensed', {}))
    return found


def chat_messages(history: Dict[str, Any]) -> List[Dict[str, str]]:
    messages = []
    previous = None
    for message in history['messages']:
        if message['role'] == 'user':
            content = time_note(message['time'], previous) + sensed_note(message.get('sensed', {})) + message['content']
        else:
            # She copies an action she once made up, like [pausing Spotify]
            content = mood_tags.TAG.sub('', message['content'])
        messages.append({'role': message['role'], 'content': content})
        previous = message['time']
    return messages


def _day(message: Dict[str, Any]) -> Optional[str]:
    return message['time'][:10] if message['time'] else None


def summary_piece(summary: str, limit: int) -> Tuple[List[str], str]:
    sentences = re.split(r'(?<=[.!?])\s+', summary.strip())
    piece = [sentences.pop(0)]
    while sentences and tokens(' '.join(piece + sentences[:1])) <= limit:
        piece.append(sentences.pop(0))
    return piece, ' '.join(sentences)


def by_day(messages: List[Dict[str, Any]]) -> List[Tuple[Optional[str], List[Dict[str, Any]]]]:
    days = list(dict.fromkeys(_day(message) for message in messages))
    return [(day, [message for message in messages if _day(message) == day]) for day in days]


def transcript(messages: List[Dict[str, Any]]) -> str:
    lines = []
    day = ''
    for message in messages:
        if _day(message) != day:
            day = _day(message)
            lines.append(f'[{day_name(day)}]' if day else '[Before]')
        lines.append(f"{'User' if message['role'] == 'user' else 'Asuka'}: {message['content']}")
    return '\n'.join(lines)


def oldest_chunk(messages: List[Dict[str, Any]], limit: int) -> int:
    # Cut where the user starts talking, so a reply stays with what it answers
    cut, size = 0, 0
    while cut < len(messages) and (size < limit or messages[cut]['role'] != 'user'):
        size += tokens(messages[cut]['content'])
        cut += 1
    return cut


def _same(text: str, other: str) -> bool:
    return ' '.join(text.lower().rstrip('.').split()) == ' '.join(other.lower().rstrip('.').split())


def apply_fact_changes(facts: List[Dict[str, str]], changes: Dict[str, Any], day: str) -> List[Dict[str, str]]:
    kept: List[Optional[Dict[str, str]]] = list(facts)
    added = []
    changed = 0
    for item in changes['facts']:
        text = item['fact'].strip()
        # An empty one would wipe the fact it replaces
        if not text.strip('. '):
            continue
        number = item['replaces']
        if number is not None and 1 <= number <= len(facts):
            if kept[number - 1] and _same(text, kept[number - 1]['text']):
                continue
            if changed < MAX_FACT_CHANGES:
                kept[number - 1] = {'text': text, 'date': day}
                changed += 1
            else:
                logger.info(f'Skipped a change, too many in one go: {text}')
        elif not any(_same(text, fact['text']) for fact in facts + added):
            added.append({'text': text, 'date': day})
    listed = [item['fact'] for item in changes['facts']]
    for item in changes['no_longer_true']:
        number = item['number']
        if not 1 <= number <= len(facts) or any(_same(text, facts[number - 1]['text']) for text in listed):
            # Listed again in the same answer, so it was only said again
            continue
        if kept[number - 1] is not facts[number - 1]:
            # A new fact already took its place
            continue
        if changed < MAX_FACT_CHANGES:
            logger.info(f"Forgot: {facts[number - 1]['text']} ({item['user_words']})")
            kept[number - 1] = None
            changed += 1
        else:
            logger.info(f"Skipped forgetting, too many changes in one go: {facts[number - 1]['text']}")
    return [fact for fact in kept if fact and fact['text']] + added


def _user_said(quote: str, text: str) -> bool:
    said = set(re.findall(r"[\w']+", ' '.join(line for line in text.splitlines() if line.startswith('User: ')).lower()))
    # Short words like 'I' and 'the' are in almost any line, so only the longer ones count
    words = [word for word in re.findall(r"[\w']+", quote.lower()) if len(word) > 3]
    return bool(words) and sum(word in said for word in words) * 2 >= len(words)


def _numbered(facts: List[Dict[str, str]]) -> str:
    return '\n'.join(f"{number}. {fact['text']}" for number, fact in enumerate(facts, 1))


def update_facts(chat: Chat, facts: List[Dict[str, str]], text: str, day: str) -> List[Dict[str, str]]:
    known = _numbered(facts) or 'None yet.'
    changes = json.loads(chat(FACTS_PROMPT.format(facts=known, conversation=text), FACTS_SCHEMA, 1024))
    # A fact only goes when the user really said so, a made up quote doesn't count
    changes['no_longer_true'] = [item for item in changes['no_longer_true'] if _user_said(item['user_words'], text)]
    return apply_fact_changes(facts, changes, day)


def facts_from_notes(chat: Chat, facts: List[Dict[str, str]], notes: str, day: str) -> List[Dict[str, str]]:
    known = _numbered(facts) or 'None yet.'
    answer = json.loads(chat(NOTES_PROMPT.format(facts=known, notes=notes), NOTES_SCHEMA, 1024))
    changes = {'facts': [{'fact': text, 'replaces': None} for text in answer['facts']], 'no_longer_true': []}
    return apply_fact_changes(facts, changes, day)


def write_diary(chat: Chat, diary: List[Dict[str, Any]], messages: List[Dict[str, Any]],
                facts: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    diary = [dict(entry) for entry in diary]
    days = by_day(messages)
    for day, said in days:
        entry = next((entry for entry in diary if entry['start'] == day and (day is None or entry['end'] == day)), None)
        earlier = entry['text'] if entry else 'Nothing yet.'
        # Without what she knows, a cat mentioned only by name turns into a dog
        prompt = DIARY_PROMPT.format(facts=_facts_text(facts) or 'Nothing yet.', earlier=earlier,
                                     conversation=transcript(said))
        text = chat(prompt, None, 200).strip()
        if not text:
            # An empty entry would only take up a line, the facts from this part are kept anyway
            logger.error(f"Failed to write the diary entry for {day or 'the old messages'}: the answer was empty")
            continue
        if entry:
            entry['text'] = text
        elif day:
            diary.append({'start': day, 'end': day, 'text': text})
        else:
            first = next((d for d, _ in days if d), datetime.date.today().isoformat())
            diary.append({'start': None, 'end': first, 'text': text})
    return sorted(diary, key=lambda entry: (entry['start'] or '', entry['end']))


def _facts_text(facts: List[Dict[str, str]]) -> str:
    return '\n'.join(fact['text'] for fact in facts)


def _diary_text(diary: List[Dict[str, Any]]) -> str:
    return '\n'.join(f"{entry_dates(entry)}: {entry['text']}" for entry in diary)


def _date(month: str, day: str, year: str) -> Optional[datetime.date]:
    for form in ('%B %d %Y', '%b %d %Y'):
        try:
            return datetime.datetime.strptime(f'{month} {day} {year}', form).date()
        except ValueError:
            # Some other word before a number, like 'Lesson 30, 2026'
            continue
    return None


def _plan_date(fact: Dict[str, str]) -> Optional[datetime.date]:
    found = [_date(*parts) for parts in re.findall(r'([A-Z][a-z]+)\.? (\d{1,2})(?:st|nd|rd|th)?, (\d{4})', fact['text'])]
    dates = [date for date in found if date]
    # A leftover 'tomorrow' or 'tonight' counts from the day the fact was heard, 'today' is usually done
    heard = datetime.date.fromisoformat(fact['date'])
    if re.search(r'\btomorrow\b', fact['text'], re.I):
        dates.append(heard + datetime.timedelta(days=1))
    if re.search(r'\btonight\b', fact['text'], re.I):
        dates.append(heard)
    return max(dates, default=None)


def _past(fact: Dict[str, str], today: datetime.date) -> bool:
    plan = _plan_date(fact)
    return plan is not None and plan < today


def follow_ups(history: Dict[str, Any], today: datetime.date) -> List[str]:
    # Only days before today, so the prompt and Ollama's cache stay the same all day
    days = [message['time'][:10] for message in history['messages'] if message['time']]
    last = max([day for day in days + [entry['end'] for entry in history['diary']] if day < today.isoformat()],
               default='')
    if not last:
        # No idea when you last talked, every old plan would come up
        return []
    plans = []
    for fact in history['facts']:
        plan = _plan_date(fact)
        if not plan or not last <= plan.isoformat() < today.isoformat():
            continue
        # A date heard on the same day is usually something that already happened
        if fact['date'] < plan.isoformat() or re.search(r'\btonight\b', fact['text'], re.I):
            plans.append((plan, fact['text']))
    return [text for _, text in sorted(plans)[-MOST_FOLLOW_UPS:]]


def _drop_least(chat: Chat, facts: List[Dict[str, str]], limit: int) -> List[Dict[str, str]]:
    try:
        least = json.loads(chat(LEAST_PROMPT.format(facts=_numbered(facts)), LEAST_SCHEMA, 200))['matters_least']
    except json.JSONDecodeError as e:
        logger.error(f'Failed to rank facts: {e}')
        return facts
    gone = set()
    for number in least:
        if tokens(_facts_text([fact for index, fact in enumerate(facts) if index not in gone])) <= limit:
            break
        if 1 <= number <= len(facts) and number - 1 not in gone and not PINNED.search(facts[number - 1]['text']):
            logger.info(f"Dropped fact: {facts[number - 1]['text']}")
            gone.add(number - 1)
    return [fact for index, fact in enumerate(facts) if index not in gone]


def trim_facts(chat: Chat, facts: List[Dict[str, str]], limit: int) -> List[Dict[str, str]]:
    if tokens(_facts_text(facts)) <= limit:
        return facts
    # The oldest facts are often the ones that matter most, like the user's name, so it picks what goes
    facts = _drop_least(chat, facts, limit)
    today = datetime.date.today()
    # Still too long, so plans that are over go first, then the facts heard about longest ago
    while facts and tokens(_facts_text(facts)) > limit:
        # Only pinned facts left, so one of those has to go
        candidates = [fact for fact in facts if not PINNED.search(fact['text'])] or facts
        oldest = min(candidates, key=lambda fact: (not _past(fact, today), fact['date']))
        logger.info(f"Dropped fact: {oldest['text']}")
        facts = [fact for fact in facts if fact is not oldest]
    return facts


def _level(entry: Dict[str, Any]) -> int:
    if entry['start'] is None:
        return 3
    days = (datetime.date.fromisoformat(entry['end']) - datetime.date.fromisoformat(entry['start'])).days + 1
    return 0 if days == 1 else 1 if days <= 7 else 2 if days <= 31 else 3


def _group_of(entry: Dict[str, Any]) -> Any:
    # Days go together by week, weeks by month, months by year, anything longer all together
    level = _level(entry)
    if level == 3:
        return level
    start = datetime.date.fromisoformat(entry['start'])
    return level, (start.isocalendar()[:2], (start.year, start.month), start.year)[level]


def oldest_group(diary: List[Dict[str, Any]]) -> Tuple[int, int]:
    start = 0
    while start < len(diary):
        end = start + 1
        while end < len(diary) and _group_of(diary[end]) == _group_of(diary[start]):
            end += 1
        if end - start > 1:
            return start, end
        start = end
    # Nothing goes together, so the two oldest become one
    return 0, min(2, len(diary))


def roll_up_diary(chat: Chat, diary: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    diary = [dict(entry) for entry in diary]
    while diary and tokens(_diary_text(diary)) > limit:
        start, end = oldest_group(diary)
        group = diary[start:end]
        text = chat(MERGE_DIARY_PROMPT.format(entries=_diary_text(group)), None, 150).strip()
        if not text:
            # Stopping would leave it too long for good, the same answer comes every time
            logger.error(f'Failed to merge the diary from {entry_dates(group[0])}: the answer was empty, '
                         'keeping the first sentences')
            text = ' '.join(re.split(r'(?<=[.!?])\s+', entry['text'].strip())[0] for entry in group)
        diary[start:end] = [{'start': group[0]['start'], 'end': group[-1]['end'], 'text': text}]
        # One entry left can only get shorter once, a limit smaller than that would loop forever
        if end - start == 1:
            break
    return diary


def system_prompt(persona: str, history: Dict[str, Any], today: datetime.date, surroundings: str = '') -> str:
    prompt = f'{persona}\n\nToday is {day_name(today.isoformat())}.{surroundings}'
    if history['facts']:
        prompt += '\n\nWhat you know about the user:\n' + '\n'.join(fact['text'] for fact in history['facts'])
    if history['diary']:
        prompt += '\n\nWhat happened in your earlier conversations with the user:\n' + '\n'.join(
            f"{entry_dates(entry)}: {entry['text']}" for entry in history['diary'])
    plans = follow_ups(history, today)
    if plans:
        prompt += "\n\nThese plans of the user happened since you last talked, ask how they went if you haven't yet:\n"
        prompt += '\n'.join(plans)
    return prompt
