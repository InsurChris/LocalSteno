# Privacy and the law

*[Deutsche Fassung](datenschutz.md)*

*The following is general information, not legal advice. Laws differ between countries; please check what applies where you and the other participants are.*

## What happens technically

In normal operation, no audio is written to any storage medium. Audio stays briefly in memory, is recognised there and then discarded; only the recognised text is saved.

In dictation too, no audio files or dictation logs are written to disk by default. For the learning feature, the last dictated text stays in memory for up to 10 minutes by default (can be switched off in the menu). If you want to keep audio and text on disk for a few days for troubleshooting, you have to switch that on explicitly in the menu.

## Recording laws

Many jurisdictions regulate recording conversations. Some require the consent of only one party, others of everyone involved (“two-party” or “all-party consent”, for example in several US states). In Germany, § 201 of the Criminal Code penalises recording the non-public spoken word *on a sound carrier*. Since normal operation creates no audio file, the prevailing view in German legal literature is that this is not a recording in that sense, but there is no supreme court ruling yet on temporary buffers in AI live transcription. Wherever you are, please note:

1. The two optional switches “Record my own microphone audio” and “Measuring mode” really do create an audio file. Anyone switching them on is recording, and recording laws apply directly. Both switches are off at every start and after every recording.
2. Data protection law applies to the saved text transcripts regardless of recording laws.

## Data protection (GDPR)

In the EU, the clearest and safest legal basis under the GDPR is the **informed consent** of everyone involved (Art. 6(1)(a); for special categories such as health data, Art. 9(2)(a)). In addition, the Bavarian data protection authority (BayLDA, 15th activity report 2025, chapter 13.1) found that a transient live transcription without permanent audio storage can, in individual cases, also rest on **legitimate interest** (Art. 6(1)(f)), but only where transcription is strictly necessary, everyone has been informed beforehand (Art. 13), anyone can object effectively even during the conversation (Art. 21), and no special categories of data such as health data are involved (Art. 9).

## In practice

Tell everyone involved openly beforehand, obtain consent and keep transcripts as short and lean as possible. LocalSteno supports this with the checkbox “Everyone involved has consented”, without which no recording starts. If you save the checkbox with “Save settings”, it remains your responsibility to actually obtain consent for every conversation.
