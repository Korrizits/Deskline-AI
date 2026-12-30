import audioop
import datetime
import json
import re
import subprocess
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
    return re.sub(r"[^a-z0-9' ]+",' ',text.lower()).strip().replace('  ',' ')


def answer(text, history, schedule):
    text = re.sub(r'^(?:please |can you |could you )| please$', '', text)
    if text in ('help','what can you do','what can i say'):
        return 'Ask a question, say open calculator, or say call me in ten seconds.'
    if text in ('what time is it','tell me the time','time'):
        return datetime.datetime.now().strftime("It's %#I:%M %p.")
    apps = {'open calculator':'calc.exe', 'open notepad':'notepad.exe'}
    if text in apps:
        subprocess.Popen(['C:/Windows/System32/'+apps[text]])
        return 'Opening '+text[5:]
    match = re.fullmatch(r'call me (?:back )?(?:in|and) (\w+) (seconds?|minutes?|hours?)(?: (?:to|about) (.+))?', text)
    if match:
        number, unit, message = match.groups()
        words = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()
        count = int(number) if number.isdigit() else words.index(number) if number in words else 0
        if 1 <= count <= 20:
            schedule(count*{'s':1,'m':60,'h':3600}[unit[0]], message or 'Here is your scheduled call.')
            return f'I will call you in {number} {unit}.'
        return 'Please use a number from one to twenty.'
    system = 'You are Deskline, a friendly phone assistant. Answer in one short spoken sentence. No formatting. You cannot execute actions or set reminders yourself.'
    user = dict(role='user', content=text)
    data = dict(messages=[dict(role='system',content=system),*history[-6:],user],
                max_tokens=64,temperature=0.35,stream=True)
    return generate(data,history,user)


def generate(data, history, user):
    request = urllib.request.Request('http://127.0.0.1:8177/v1/chat/completions',
        json.dumps(data).encode(), {'Content-Type':'application/json'})
    result = ''
    with urllib.request.urlopen(request,timeout=15) as response:
        for line in response:
            if line.startswith(b'data: [DONE]'):
                break
            if line.startswith(b'data: '):
                result += json.loads(line[6:])['choices'][0]['delta'].get('content') or ''
                if re.search(r'[.!?]\s*$', result) and len(result)>12:
                    break
    if history and result.strip() == history[-1]['content'].strip():
        history.clear()
        return 'Let me try again. Can you rephrase that?'
    history.extend([user,dict(role='assistant',content=result)])
    return result.strip() or 'Please try again.'


if __name__ == '__main__':
    for phrase in ['what time is it','call me in ten seconds','what is the capital of france']:
        start = time.monotonic()
        audio = speak(phrase)
        heard = recognize(audio)
        print(len(audio)/8000, heard, answer(heard,[],print), round(time.monotonic()-start,2))

