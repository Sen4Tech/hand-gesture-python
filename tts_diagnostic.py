# tts_diagnostic_id.py — Uji TTS Bahasa Indonesia (khusus id-ID) + Azure/Google auto-pick
# Jalankan: python tts_diagnostic_id.py

import os, platform, sys

SAMPLE_ID = "Halo, ini uji coba suara bahasa Indonesia. Satu dua tiga."
TTS_RATE = 175
TTS_VOLUME = 1.0

FORCE_SAPI_TOKEN = "HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens\MSTTS_V110_idID_Andika"

FORCE_AUDIO_OUTPUT_MATCH = ""  # misal: "Headphones" atau "Speakers"

# Strict: hanya izinkan voice Indonesia. Jika bukan Indonesia, jangan bicara.
STRICT_ID_ONLY = True

INDO_KEYWORDS = ("indonesian", "bahasa indonesia", "id-id", "id_id", "dita", "andika")
HIVES = [
    r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices",
    r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices",
]

AZURE_PREF  = ["id-ID-DitaNeural", "id-ID-GadisNeural"]                 # Dita bila tersedia, else Gadis (female)
GOOGLE_PREF = ["id-ID-Neural2-A", "id-ID-Wavenet-A", "id-ID-Standard-A"] # female dulu

def _is_indo_like(text: str) -> bool:
    low = (text or "").lower()
    return any(k in low for k in INDO_KEYWORDS)

def _score_indo(text: str) -> int:
    low = (text or "").lower()
    score = 0
    if "dita" in low: score += 50
    if "andika" in low: score += 30
    if ("indonesian" in low) or ("bahasa indonesia" in low) or ("id-id" in low) or ("id_id" in low): score += 20
    if ("female" in low) or ("wanita" in low) or ("perempuan" in low): score += 10
    return score

def _langs_to_text(langs):
    try:
        if isinstance(langs, (list, tuple)):
            parts = []
            for x in langs:
                if isinstance(x, (bytes, bytearray)):
                    try: parts.append(x.decode(errors="ignore"))
                    except Exception: parts.append(str(x))
                else:
                    parts.append(str(x))
            return " ".join(parts)
        return str(langs or "")
    except Exception:
        return ""

def section(title):
    print("\n" + title)
    print("-" * len(title))

def _sapi_set_audio_output(spvoice, want_match: str):
    """Set audio output device yang deskripsinya mengandung substring tertentu."""
    if not want_match:
        return False
    want = want_match.lower()
    try:
        from comtypes.client import CreateObject
        cat_out = CreateObject("SAPI.SpObjectTokenCategory")
        cat_out.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\AudioOutput", False)
        toks = cat_out.EnumerateTokens()
        for i in range(toks.Count):
            t = toks.Item(i)
            desc = (t.GetDescription() or "")
            if want in desc.lower():
                spvoice.AudioOutput = t
                print(f"[SAPI] AudioOutput set to: {desc} | {t.Id}")
                return True
    except Exception as e:
        print("[SAPI] Set audio output warn:", e)
    print(f"[SAPI] AudioOutput match '{want_match}' tidak ditemukan; pakai default.")
    return False

def _looks_indonesian(desc: str, tok_id: str) -> bool:
    return _is_indo_like((desc or "") + " " + (tok_id or ""))

print("Python:", platform.python_version(), "| OS:", platform.system(), platform.release())

# [1] winsound
section("[1] winsound beep (880Hz, 400ms)")
try:
    import winsound
    winsound.Beep(880, 400)
    print("OK (jika terdengar bunyi beep)")
except Exception as e:
    print("FAIL:", e)

# [2] pyttsx3 — hanya kandidat Indonesia
section("[2] pyttsx3 (SAPI5) — uji voice Bahasa Indonesia saja")
try:
    import pyttsx3
    e = pyttsx3.init('sapi5')
    e.setProperty('rate', TTS_RATE)
    e.setProperty('volume', TTS_VOLUME)
    voices = e.getProperty('voices') or []
    candidates = []
    for idx, v in enumerate(voices):
        vid = getattr(v, "id", "")
        vname = getattr(v, "name", "")
        vlangs = _langs_to_text(getattr(v, "languages", ""))
        line = f"ID: {vid} | Name: {vname} | Langs: {vlangs}"
        if _is_indo_like(line):
            candidates.append((idx, v, line))
    print("Total voices terdeteksi:", len(voices))
    print("Kandidat Indonesia (pyttsx3):", len(candidates))
    for idx, v, line in candidates:
        print(f"  [{idx}] {line}")
    if not candidates:
        print("  (Tidak menemukan voice Indonesia di pyttsx3/SAPI5.)")
    else:
        best = max(candidates, key=lambda t: _score_indo(t[2]))
        for idx, v, _ in candidates:
            try:
                e.setProperty('voice', v.id)
                print(f"  -> Tes pyttsx3 voice [{idx}] {getattr(v,'name','')}")
                e.say(SAMPLE_ID); e.runAndWait()
            except Exception as ee:
                print(f"    (Gagal voice {idx}):", ee)
        try:
            e.setProperty('voice', best[1].id)
            print(f"\n  -> Tes pyttsx3 'best Indonesian': {getattr(best[1],'name','')}")
            e.say(SAMPLE_ID); e.runAndWait()
        except Exception as ee:
            print("    (Gagal best Indonesian pyttsx3):", ee)
    print("Selesai pyttsx3.")
except Exception as e:
    print("FAIL:", e)

# [3] SAPI comtypes — FORCE Andika + hanya kandidat Indonesia
section("[3] SAPI (comtypes) — uji voice Indonesia + audio outputs")
try:
    from comtypes.client import CreateObject
    v = CreateObject("SAPI.SpVoice")
    try:
        v.Rate = 0
        v.Volume = int(TTS_VOLUME * 100)
    except Exception:
        pass

    # Paksa audio output (opsional)
    if FORCE_AUDIO_OUTPUT_MATCH:
        _sapi_set_audio_output(v, FORCE_AUDIO_OUTPUT_MATCH)

    # -- 3A: Paksa pakai token Andika bila ada --
    forced_used = False
    if FORCE_SAPI_TOKEN:
        try:
            cat_voices = CreateObject("SAPI.SpObjectTokenCategory")
            found_tok = None
            for hive in HIVES:
                try:
                    cat_voices.SetId(hive, False)
                    toks = cat_voices.EnumerateTokens()
                    for i in range(toks.Count):
                        t = toks.Item(i)
                        if (t.Id or "").lower() == FORCE_SAPI_TOKEN.lower():
                            found_tok = t
                            break
                    if found_tok: break
                except Exception:
                    continue
            if found_tok:
                v.Voice = found_tok
                desc = found_tok.GetDescription() or ""
                print("-> Pakai token SAPI (forced):", desc, "|", found_tok.Id)
                if (not STRICT_ID_ONLY) or _looks_indonesian(desc, found_tok.Id):
                    v.Speak(SAMPLE_ID)
                else:
                    print("[SAPI] Voice bukan Indonesia; strict mode aktif, skip speak.")
                forced_used = True
            else:
                print("  (Token SAPI paksa tidak ditemukan, lanjut scan otomatis)")
        except Exception as e:
            print("  (Gagal pakai token paksa):", e)

    # -- 3B: Scan kandidat Indonesia (hanya Indonesia) --
    best_tok, best_tok_score = None, -1
    total_candidates = 0
    for hive in HIVES:
        try:
            cat_voices = CreateObject("SAPI.SpObjectTokenCategory")
            cat_voices.SetId(hive, False)
            v_toks = cat_voices.EnumerateTokens()

            # filter hanya Indonesia
            cands = []
            for i in range(v_toks.Count):
                t = v_toks.Item(i)
                desc = (t.GetDescription() or "")
                tok_id = (t.Id or "")
                if _looks_indonesian(desc, tok_id):
                    cands.append((i, t, desc, tok_id))
            print(f"\nHive: {hive}")
            print("  Kandidat Indonesia:", len(cands))
            for i, t, desc, tok_id in cands:
                print(f"   - [{i}] {desc} | {tok_id}")
            total_candidates += len(cands)

            for i, t, desc, tok_id in cands:
                try:
                    v.Voice = t
                    print(f"  -> Coba SAPI [{i}] {desc}")
                    if (not STRICT_ID_ONLY) or _looks_indonesian(desc, tok_id):
                        v.Speak(SAMPLE_ID)
                    sc = _score_indo(desc + " " + tok_id)
                    if sc > best_tok_score:
                        best_tok_score, best_tok = sc, t
                except Exception as ee:
                    print(f"    (Gagal voice {i}):", ee)
        except Exception as e:
            print(f"(Gagal akses hive {hive}):", e)

    if total_candidates == 0:
        print("\nTidak menemukan voice Indonesia di SAPI/OneCore.")
    elif best_tok and not forced_used:
        try:
            v.Voice = best_tok
            print(f"\n-> Tes SAPI 'best Indonesian' (score {best_tok_score}): {best_tok.GetDescription()}")
            if (not STRICT_ID_ONLY) or _looks_indonesian(best_tok.GetDescription(), best_tok.Id):
                v.Speak(SAMPLE_ID)
            print("Token terbaik:", best_tok.Id)
        except Exception as e:
            print("  (Gagal set best Indonesian SAPI):", e)

    # Audio outputs (list)
    try:
        cat_out = CreateObject("SAPI.SpObjectTokenCategory")
        cat_out.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\AudioOutput", False)
        o_toks = cat_out.EnumerateTokens()
        print("\nAudio Outputs (SAPI):", o_toks.Count)
        for i in range(o_toks.Count):
            t = o_toks.Item(i)
            print(f"  [{i}] {t.GetDescription()} | {t.Id}")
    except Exception as e:
        print("  (Gagal baca audio outputs):", e)

    print("\nSelesai uji SAPI.")
except Exception as e:
    print("FAIL:", e)

# [4] Azure Speech — id-ID auto-pick (cari 'Dita', fallback female 'Gadis')
section("[4] Azure Speech — list & uji voices id-ID (opsional)")
AZURE_KEY    = os.environ.get("AZURE_SPEECH_KEY")
AZURE_REGION = os.environ.get("AZURE_SPEECH_REGION")

if not AZURE_KEY or not AZURE_REGION:
    print("Lewati: set env AZURE_SPEECH_KEY dan AZURE_SPEECH_REGION untuk mengaktifkan Azure.")
else:
    try:
        import azure.cognitiveservices.speech as speechsdk
        speech_config = speechsdk.SpeechConfig(subscription=AZURE_KEY, region=AZURE_REGION)
        result = speechsdk.SpeechSynthesizer.get_voices_async(speech_config).get()
        all_voices = result.voices or []
        id_voices = [v for v in all_voices if getattr(v, "locale", "") == "id-ID"]
        print("Voices id-ID (Azure):", len(id_voices))
        names = [v.short_name for v in id_voices]
        for i, v in enumerate(id_voices):
            print(f"  [{i}] {v.short_name} | Gender: {v.gender} | LocalName: {getattr(v,'local_name','')}")
        pick_name = None
        for cand in AZURE_PREF:
            if cand in names:
                pick_name = cand; break
        if not pick_name and names:
            female = [v.short_name for v in id_voices if str(v.gender).lower().endswith("female")]
            pick_name = female[0] if female else names[0]
        if pick_name:
            print(f"  -> Mencoba Azure voice: {pick_name}")
            speech_config.speech_synthesis_voice_name = pick_name
            synth = speechsdk.SpeechSynthesizer(speech_config=speech_config)  # default speaker
            synth.speak_text_async(SAMPLE_ID).get()
            print("  Gunakan nama ini di app utama (Azure):", pick_name)
        else:
            print("  (Tidak ada voice id-ID pada subscription/region ini.)")
    except Exception as e:
        print("Gagal Azure Speech:", e)
        print("Pastikan: pip install azure-cognitiveservices-speech & env benar.")

# [5] Google Cloud TTS — id-ID auto-pick (prioritas female)
section("[5] Google Cloud TTS — list & uji voices id-ID (opsional)")
GOOGLE_CRED = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
if not GOOGLE_CRED or not os.path.isfile(GOOGLE_CRED):
    print("Lewati: set env GOOGLE_APPLICATION_CREDENTIALS ke path JSON service account.")
else:
    try:
        from google.cloud import texttospeech
        from playsound import playsound
        client = texttospeech.TextToSpeechClient()
        voices = client.list_voices().voices or []
        id_voices = [v for v in voices if "id-ID" in (v.language_codes or [])]
        print("Voices id-ID (Google):", len(id_voices))
        names = [v.name for v in id_voices]
        for i, v in enumerate(id_voices):
            g = texttospeech.SsmlVoiceGender(v.ssml_gender).name
            print(f"  [{i}] {v.name} | Gender: {g} | SampleRate: {v.natural_sample_rate_hertz}")
        pick_name = None
        for cand in GOOGLE_PREF:
            if cand in names:
                pick_name = cand; break
        if not pick_name and id_voices:
            female = [v.name for v in id_voices if v.ssml_gender == texttospeech.SsmlVoiceGender.FEMALE]
            pick_name = female[0] if female else id_voices[0].name
        if pick_name:
            print(f"  -> Mencoba Google voice: {pick_name}")
            input_ = texttospeech.SynthesisInput(text=SAMPLE_ID)
            voice  = texttospeech.VoiceSelectionParams(language_code="id-ID", name=pick_name)
            audio_config = texttospeech.AudioConfig(audio_encoding=texttospeech.AudioEncoding.MP3)
            audio = client.synthesize_speech(input=input_, voice=voice, audio_config=audio_config)
            outpath = "google_tts_id.mp3"
            with open(outpath, "wb") as f:
                f.write(audio.audio_content)
            print("  -> Tersimpan:", outpath)
            try:
                playsound(outpath)
            except Exception as e:
                print("  (Tidak bisa auto-play, buka file mp3-nya manual)", e)
            print("  Gunakan nama ini di app utama (Google):", pick_name)
        else:
            print("  (Tidak ada voice id-ID pada project Google-mu.)")
    except Exception as e:
        print("Gagal Google Cloud TTS:", e)
        print("Pastikan: pip install google-cloud-texttospeech playsound & env benar.")

# [6] gTTS — gratis
section("[6] gTTS — uji cepat Bahasa Indonesia (gratis)")
try:
    from gtts import gTTS
    from playsound import playsound
    tts = gTTS(SAMPLE_ID, lang="id")
    outpath = "gtts_id.mp3"
    tts.save(outpath)
    print("  -> Tersimpan:", outpath)
    try:
        playsound(outpath)
    except Exception as e:
        print("  (Tidak bisa auto-play, buka file mp3-nya manual)", e)
except Exception as e:
    print("Lewati gTTS:", e)

print("\nSelesai. Jika tidak ada voice Indonesia di [2]/[3], tambahkan dari:")
print("Settings > Time & language > Speech > Add voices > Bahasa Indonesia (Microsoft Andika/Dita).")
print("Atau gunakan Azure/Google di [4]/[5]. Nama voice yang dipakai sudah dicetak di atas.")
