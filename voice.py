import audioop
import datetime
import json
import re
import subprocess
import time
import urllib.request

import vosk
import win32com.client as com

vosk.SetLogLevel(-1)
model = vosk.Model('.local/vosk-model-small-en-us-0.15')
speaker = com.Dispatch('SAPI.SpVoice')
speaker.Rate = 2


def speak(text):
    stream = com.Dispatch('SAPI.SpMemoryStream')
    stream.Format.Type = 6  # mono 8 kHz, signed 16-bit
    speaker.AllowAudioOutputFormatChangesOnNextSet = False
    speaker.AudioOutputStream = stream
    speaker.Speak(text, 16)  # literal text, never interpret XML
    return audioop.lin2ulaw(bytes(stream.GetData()), 2)


def recognize(data):
    rec = vosk.KaldiRecognizer(model, 16000)
    pcm = audioop.ratecv(audioop.ulaw2lin(data,2),2,1,8000,16000,None)[0]
    rec.AcceptWaveform(pcm)
    return json.loads(rec.FinalResult())['text']


def answer(text, history, schedule):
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
        count = words.index(number) if number in words else 0
        if count:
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
    history.extend([user,dict(role='assistant',content=result)])
    return result.strip() or 'Please try again.'


if __name__ == '__main__':
    for phrase in ['what time is it','call me in ten seconds','what is the capital of france']:
        start = time.monotonic()
        audio = speak(phrase)
        heard = recognize(audio)
        print(len(audio)/8000, heard, answer(heard,[],print), round(time.monotonic()-start,2))

