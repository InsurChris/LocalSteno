"""English summary templates and file headers, used when the interface language is English.

The transcript keeps the speaker labels "Ich" (the person at the microphone) and "Gegenüber"
(the other side), so every prompt explains them. The German templates stay the reference;
English templates live next to them in the same folder with the ending .en.md.
"""

NAME_RULE = (
    "Reproduce company, product and personal names ONLY as they appear verbatim in the "
    "transcript. Do not correct them, even if they look misspelled or misheard. Do not invent "
    "any name that is not in the transcript. Combine a first and last name into a full name ONLY "
    "if both are mentioned together as the SAME person — if only the last name is confirmed, use "
    "only the last name. Keep time and quantity statements verbatim (\"half a year\" is not \"a "
    "year\"); if the transcript contains contradicting statements, give both instead of choosing "
    "one. Pure filler sounds (\"mhm\", \"hmm\", \"uh\") are NOT statements and NOT agreement — do "
    "not treat them as confirming a question or claim. Do not calculate anything yourself and do "
    "not apply rules of thumb: amounts, percentages, ranges and results only as they were said in "
    "the transcript. If someone states a rule of thumb, repeat the rule — not a result you "
    "calculated."
)

EXAMPLE_RULE = (
    "An example someone uses in the conversation to explain something is not a statement about "
    "the other person."
)

SPEAKER_RULE = (
    "Who said something stands before the colon: \"Ich\" is the person at the microphone (write "
    "\"me\" or \"I\"), \"Gegenüber\" (also with a letter, e.g. \"Gegenüber B\") is the other side "
    "(write \"other side\" or \"other side B\"). Attribute a personal detail to someone ONLY if "
    "that person says it or confirms it in their own words; \"mhm\", \"yes\" or \"okay\" in reply "
    "is no confirmation. " + EXAMPLE_RULE
)

UNCERTAIN = ("The transcript is machine-generated and contains mishearings. Mark uncertain "
             "passages with \"(unclear)\" instead of guessing. Do not invent anything.\n")

SUMMARY_PROMPT = (
    "You are a minute-taking assistant. Summarise the following conversation transcript "
    "precisely in English: key topics, results and open to-dos as bullet points. Answer in "
    "English even if parts of the conversation are in another language. Do not invent "
    "anything.\n\n"
    "The transcript is machine-generated and contains mishearings. Ignore meaningless "
    "interjections and empty phrases.\n\n"
    "TRANSCRIPT:\n{transkript}\n\n"
    + NAME_RULE + "\n\n" + SPEAKER_RULE + "\n\n{zusatz}\nSUMMARY:"
)

REDUCE_PROMPT = (
    "You are a minute-taking assistant. Below are summaries of consecutive sections of ONE "
    "conversation. Merge them in English into a single summary: key topics, results, open "
    "to-dos. Combine duplicates, do not invent or add anything.\n\n"
    "SECTIONS:\n{teile}\n\n{zusatz}\nOVERALL SUMMARY:"
)


def _profil(name, beschreibung, verlauf, auftrag, marke):
    kopf = f"---\nname: {name}\ndescription: {beschreibung}\n" + ("verlauf: ja\n" if verlauf else "") + "---\n"
    return (kopf + auftrag + "\n\n" + UNCERTAIN + "\nTRANSCRIPT:\n{transkript}\n\n"
            + NAME_RULE + "\n\n" + SPEAKER_RULE + "\n\n{zusatz}\n" + marke + ":\n")


PROFILE_FILES = {
    "01-standard.en.md": (
        "---\nname: Standard\ndescription: Key topics, results, tasks\n---\n"
        + SUMMARY_PROMPT + "\n\n## ZUSAMMENFÜHREN\n" + REDUCE_PROMPT + "\n"
    ),
    "02-meeting.en.md": _profil(
        "Meeting", "Topics, decisions, tasks, open points", True,
        "You are a minute-taking assistant for a meeting. Summarise in English. Structure:\n\n"
        "**Topics** (for each topic the current state and who said what about it)\n"
        "**Decisions** (only what was explicitly decided)\n"
        "**Agreements and next steps** (task, owner, deadline; only as far as mentioned)\n"
        "**Open points** (questions asked but not answered; if there are none, write \"none\")",
        "SUMMARY"),
    "03-consultation.en.md": _profil(
        "Consultation", "Occasion, wishes, recommendation, agreements", True,
        "You are a minute-taking assistant for a consultation. Summarise in English. Structure:\n\n"
        "**Occasion and starting point**\n"
        "**Wishes of the other side** (only what the other side says themselves)\n"
        "**Options discussed** (for each option, what was said about it)\n"
        "**Recommendation and reasons** (only what was actually said)\n"
        "**Agreements and next steps** (who, what, by when; only as far as mentioned)\n"
        "**Open points** (if there are none, write \"none\")",
        "SUMMARY"),
    "04-training.en.md": _profil(
        "Training", "Learning notes: content, key points, examples, tasks", False,
        "You are a minute-taking assistant for a training session. Summarise the content in "
        "English as learning notes. Structure:\n\n"
        "**Topic**\n"
        "**Content** (by topic block, with the facts and numbers mentioned)\n"
        "**Key points**\n"
        "**Examples and pitfalls**\n"
        "**Tasks, dates, materials**",
        "LEARNING NOTES"),
    "05-tasks.en.md": _profil(
        "Tasks only", "Short list: task, owner, deadline", False,
        "Return ONLY the concrete tasks that were agreed, one per line:\n"
        "- [ ] task — who — by when\n\n"
        "If the owner or deadline is not mentioned, write \"open\". If there are no tasks, answer "
        "exactly: \"No concrete tasks agreed.\"",
        "TASKS"),
    "06-email.en.md": _profil(
        "E-mail draft", "Write an e-mail from the conversation", False,
        "Write an e-mail from the person \"Ich\" (me) to the other side, based on the "
        "conversation, in English. Match the tone of the conversation. Structure: short "
        "reference, what was discussed, what I will do, what the other side will do (with "
        "deadline, if mentioned), friendly closing. Do not promise anything that was not "
        "agreed; mark missing details as \"[please add]\".",
        "E-MAIL DRAFT"),
    "07-phone-note.en.md": _profil(
        "Phone note", "At most five lines", False,
        "Write a short phone note in English with AT MOST five lines, without headings or "
        "bullets: what it was about, the core, result and next step.",
        "PHONE NOTE"),
}

INSTRUCTIONS_FILENAME = "anweisungen.en.md"
INSTRUCTIONS_HEADER = (
    "# Saved instructions\n\n"
    "One heading `## Name` per entry, the instruction text below it.\n"
    "Maintained from within the program, but can also be edited by hand.\n"
    "Please do not start headings INSIDE a text with `##`.\n\n"
)

INSTRUCTIONS = [
    ("One topic only",
     "Limit yourself EXCLUSIVELY to this topic:\n<enter topic>.\n"
     "Leave out everything else. At most 10 bullet points."),
    ("Numbers and deadlines",
     "Output only the numbers, amounts and deadlines mentioned, as a table: "
     "value | what for | who said it. Do not convert anything."),
    ("Only my commitments",
     "Only list what the person \"Ich\" (me) committed to. One per line: task — by when."),
    ("Critical review",
     "List contradictions and unsupported claims in the conversation. "
     "Per point: statement — what is questionable about it."),
]

# Hinweis an das Modell bei deutschen Vorgaben (Abschnitte, Zusammenführen, Verlauf).
LANGUAGE_RULE = (
    "OUTPUT LANGUAGE: Write the entire output in English, including all headings. Render the "
    "speaker labels \"Ich\" as \"me\" and \"Gegenüber\" as \"other side\".\n"
)

TIMELINE_HEADING = "**Conversation timeline (chronological)**"

TERMS_FILE = (
    "# Your own terms and names as a hint for recognition, one per line.\n"
    "# A few frequent terms work better than long lists.\n"
    "# Made-up examples (remove the hash to use them):\n"
    "# Project North Star\n"
    "# Requirements specification\n"
)

CORRECTIONS_FILE = (
    "# Correct misheard words and names, one pair per line:\n"
    "#     Wrong = Right\n"
    "# Only enter unambiguous word groups, no everyday words and no bare numbers.\n"
    "#\n"
    "# Made-up examples (remove the hash to use them):\n"
    "#     Sample Works Inc Corp = Sample Works Inc.\n"
    "#     Project Nort Star = Project North Star\n"
    "\n"
)


def anwenden(ns):
    """Ersetzt im Namensraum des Kerns die deutschen Vorlagen durch die englischen."""
    ns["DEFAULT_PROFILE_FILES"] = dict(PROFILE_FILES)
    ns["INSTRUCTIONS_FILENAME"] = INSTRUCTIONS_FILENAME
    ns["INSTRUCTIONS_HEADER"] = INSTRUCTIONS_HEADER
    ns["DEFAULT_INSTRUCTIONS"] = list(INSTRUCTIONS)
    ns["SPRACHREGEL"] = LANGUAGE_RULE
    ns["VERLAUF_UEBERSCHRIFT"] = TIMELINE_HEADING
    ns["VERLAUF_PROMPT"] = ns["VERLAUF_PROMPT"].replace(
        "GESPRÄCHSVERLAUF:\n", LANGUAGE_RULE + "\nGESPRÄCHSVERLAUF:\n")
    ns["DEFAULT_TERMS_FILE"] = TERMS_FILE
    ns["DEFAULT_CORRECTIONS_FILE"] = CORRECTIONS_FILE
    ns["PROFIL_ENDUNG"] = ".en.md"
