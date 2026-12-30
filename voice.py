import audioop
from actions import act
import json
import re
import time
import urllib.request

import os
import numpy as np
runtime = os.add_dll_directory(os.path.abspath('.local/llama'))
from faster_whisper import WhisperModel
import win32com.client as com

model = WhisperModel('.local/base.en', device='cpu', compute_type='int8', cpu_threads=5,
                     local_files_only=True)
speaker = com.Dispatch('SAPI.SpVoice')
speaker.Rate = 2


def speak(text):
    stream = com.Dispatch('SAPI.SpMemoryStream')
    stream.Format.Type = 6  # mono 8 kHz, signed 16-bit
    speaker.AllowAudioOutputFormatChangesOnNextSet = False
    speaker.AudioOutputStream = stream
    speaker.Speak(text, 16)  # literal text, never interpret XML
    pcm = bytes(stream.GetData())
    # SAPI appends silence. Release the microphone as soon as speech finishes.
    end = len(pcm)
    while end > 1280 and audioop.rms(pcm[end-320:end],2) < 65:
        end -= 320
    return audioop.lin2ulaw(pcm[:end+960], 2)


def recognize(data):
    pcm = audioop.ratecv(audioop.ulaw2lin(data,2),2,1,8000,16000,None)[0]
    samples = np.frombuffer(pcm,dtype=np.int16).astype(np.float32) / 32768
    segments,_ = model.transcribe(samples,language='en',beam_size=1,
        condition_on_previous_text=False,temperature=0,without_timestamps=True,
        max_new_tokens=80)
    text = ' '.join(seg.text for seg in segments if seg.no_speech_prob < .8)
    return re.sub(r"[^a-z0-9' +*/-]+",' ',text.lower()).strip().replace('  ',' ')


def answer(text, history, schedule, emit=None):
    direct = act(text, schedule)
    if direct:
        return direct
    system = (
        "You're Deskline, a sharp, curious, witty voice assistant on a Windows laptop. "
        "Answer the actual question directly. Start with a direct answer under ten words. Add detail only when useful "
        "in up to two more sentences. Use plain English, no lists or markdown. "
        "If unsure, say so. You are offline. Never invent live information or claim to have "
        "performed an action. Built-in commands handle timers, notes, battery, storage, "
        "and opening Calculator, Notepad, Paint, Task Manager or File Explorer."
    )
    user = dict(role='user', content=text)
    data = dict(messages=[dict(role='system',content=system),*history[-12:],user],
                max_tokens=112,temperature=0.45,stream=True,repeat_penalty=1.1)
    return generate(data,history,user,emit)


def generate(data, history, user, emit=None):
    request = urllib.request.Request('http://127.0.0.1:8178/v1/chat/completions',
        json.dumps(data).encode(), {'Content-Type':'application/json'})
    result, pending = '', ''
    with urllib.request.urlopen(request,timeout=25) as response:
        for line in response:
            if line.startswith(b'data: [DONE]'):
                break
            if not line.startswith(b'data: '):
                continue
            delta = json.loads(line[6:])['choices'][0]['delta'].get('content') or ''
            result += delta
            pending += delta
            sentence = re.search(r'(?<!\d)[.!?]\s*$',pending)
            phrase = len(pending)>28 and re.search(r'[,;:]\s*$',pending)
            if emit and (sentence or phrase):
                emit(pending.strip())
                pending = ''
    if not result.strip():
        return 'Could you say that another way?'
    history.extend([user,dict(role='assistant',content=result.strip())])
    del history[:-12]
    return pending.strip()


if __name__ == '__main__':
    for phrase in ['what time is it','call me in ten seconds','what is the capital of france']:
        start = time.monotonic()
        audio = speak(phrase)
        heard = recognize(audio)
        print(len(audio)/8000, heard, answer(heard,[],print), round(time.monotonic()-start,2))

