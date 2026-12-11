# Privacy and the law

*[Deutsche Fassung](datenschutz.md)*

*The following is general information, not legal advice. Laws differ between countries; please check what applies where you and the other participants are.*

## What happens technically

In normal operation, no audio is written to any storage medium. Audio stays briefly in memory, is recognised there and then discarded; only the recognised text is saved.

In dictation too, no audio files or dictation logs are written to disk by default. For the learning feature, the last dictated text stays in memory for up to 10 minutes by default (can be switched off in the menu). If you want to keep audio and text on disk for a few days for troubleshooting, you have to switch that on explicitly in the menu.

## Recording laws

Many jurisdictions regulate recording conversations. Some require the consent of only one party, others of everyone involved (“two-party” or “all-party consent”, for example in several US states). In Germany, § 201 of the Criminal Code penalises recording the non-public spoken word *on a sound carrier*. LocalSteno writes no audio file in normal operation; audio stays in memory for a few seconds and is discarded after recognition. Whether such a transient buffer already counts as a “recording” has not been decided by the Federal Court of Justice, and experts disagree: part of the literature says no, while the German Association for Data Protection and Data Security (GDD) considers buffering of the audio signal regularly to be a recording that is punishable without everyone's consent (GDD short paper 4, January 2026). So do not rely on the absence of an audio file – obtain everyone's consent. Wherever you are, please note:

1. The two optional switches “Record my own microphone audio” and “Measuring mode” really do create an audio file. Anyone switching them on is recording, and recording laws apply directly. Both switches are off at every start and after every recording. Dictation has a third optional audio switch for troubleshooting (“Keep audio and text (this PC only)”); it is also off by default and saves only if you switch it on explicitly in the menu.
2. Data protection law applies to the saved text transcripts regardless of recording laws.

## Data protection (GDPR)

In the EU, the clearest legal basis under the GDPR is the **informed consent** of everyone involved (Art. 6(1)(a); for special categories such as health data, explicit consent under Art. 9(2)(a)). In addition, the Bavarian data protection authority (BayLDA, 15th activity report 2025, chapter 13.1, pp. 56 f.) assessed transcription of video conferences: it is not only possible with consent but can also rest on **legitimate interest** (Art. 6(1)(f)). This requires a documented balancing of interests: transcription must be necessary for the purpose, participants must be informed transparently, and an objection (Art. 21) must be effective even during the conversation – from then on, the objecting person is no longer transcribed. The authority names live transcription without permanent storage as a data-minimising approach. If health data or other special categories come up in the conversation, those passages must be removed from the transcript without delay and not used further.

**Speaker separation.** For “Separate multiple speakers”, LocalSteno computes numeric vectors (embeddings) from the voice. Voice is biometric data (Art. 4(14) GDPR); because the vectors only distinguish speakers within one conversation and identify no one, the BayLDA considers this, as a rule, not to be processing of special categories under Art. 9(1). LocalSteno keeps these vectors in memory only and does not store them.

## In practice

Tell everyone involved openly beforehand, obtain consent and keep transcripts as short and lean as possible. LocalSteno supports this with the checkbox “Everyone involved has consented”, without which no recording starts. If you save the checkbox with “Save settings”, it remains your responsibility to actually obtain consent for every conversation.
