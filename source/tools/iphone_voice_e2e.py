"""Browser test: on an iPhone set to Vietnamese, English is always read by an English voice. Run after build_preview.py."""
import asyncio, pathlib, sys
from playwright.async_api import async_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1'
FAKE = """(()=>{const V=(n,l,u)=>({name:n,lang:l,voiceURI:u,localService:true,default:l==='vi-VN'});
const all=[V('Linh','vi-VN','com.apple.voice.compact.vi-VN.Linh'),V('Eddy','en-US','com.apple.eloquence.en-US.Eddy'),V('Fred','en-US','com.apple.speech.synthesis.voice.Fred'),V('Samantha','en-US','com.apple.voice.compact.en-US.Samantha'),V('Daniel','en-GB','com.apple.voice.compact.en-GB.Daniel')];
const born=Date.now();window.__late=LATE;window.__said=[];
window.SpeechSynthesisUtterance=function(t){this.text=t;this.lang='';this.voice=null};
Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{speaking:false,pending:false,paused:false,getVoices:()=>window.__late>0?(window.__late--,[]):all.slice(),cancel(){},resume(){},
speak(u){window.__said.push({t:u.text,lang:u.lang,v:u.voice&&u.voice.name});setTimeout(()=>{u.onstart&&u.onstart();u.onend&&u.onend()},10)}}});})()"""
bad = []
def check(n, c, x=''):
    print(('PASS ' if c else 'FAIL ') + n, '' if c else x); c or bad.append(n)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for late in (0, 1000):
            pg = await (await b.new_context(user_agent=UA, viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)).new_page()
            errs = []; pg.on('pageerror', lambda e: errs.append(str(e))); await pg.add_init_script(FAKE.replace('LATE', str(late)))
            await pg.goto((ROOT / 'preview.html').as_uri()); await pg.wait_for_timeout(600)
            if late: await pg.evaluate('window.__late=2')
            await pg.touchscreen.tap(200, 400); await pg.wait_for_timeout(200)
            await pg.evaluate("window.__said=window.__said.filter(x=>x.t===' ');Kelvin.speakNatural([{s:0,t:'Do you speak English at work?'}],1)"); await pg.wait_for_timeout(900)
            said = await pg.evaluate('window.__said'); tag = 'late voice list' if late else 'voice list ready'
            s = [x for x in said if x['t'] != ' ']
            check(tag + ' | the sentence is read once by Samantha', len(s) == 1 and s[0]['v'] == 'Samantha' and s[0]['lang'] == 'en-US', said)
            check(tag + ' | nothing is spoken without an English language', all(x['lang'].startswith('en') for x in said), said)
            await pg.evaluate("window.__said=[];Kelvin.state.settings.accent='uk';Kelvin.speakNatural([{s:0,t:'Good morning.'}],1)"); await pg.wait_for_timeout(500)
            check(tag + ' | British accent uses Daniel', [x['v'] for x in await pg.evaluate('window.__said')] == ['Daniel'])
            await pg.evaluate("window.__said=[];Kelvin.state.settings.accent='us';Kelvin.speakNatural([{s:0,t:'Hello.'},{s:1,t:'Hi.'}],1)"); await pg.wait_for_timeout(1500)
            check(tag + ' | two speakers: no robotic second voice', [x['v'] for x in await pg.evaluate('window.__said')] == ['Samantha', 'Samantha'])
            check(tag + ' | no page errors', not errs, errs)
        await b.close()
asyncio.run(main()); print('FAILED' if bad else 'ALL PASSED'); sys.exit(bool(bad))
