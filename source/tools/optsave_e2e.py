"""Browser test: Save to Words from the answer options (Reading, Grammar, drills). Run: python tools/optsave_e2e.py [screenshot folder]"""
import asyncio, json, pathlib, sys, tempfile, urllib.request
ROOT = pathlib.Path(__file__).resolve().parent.parent
_src = (ROOT / 'tools' / 'learning_e2e.py').read_text(encoding='utf-8').replace("cwd='/home/claude/prism/tools'", "cwd=str(ROOT / 'tools')")
exec(_src[:_src.index('async def run_session')])
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()); OUT.mkdir(exist_ok=True, parents=True)
def call(fn, payload=None):
    r = urllib.request.Request('http://localhost:8766', data=json.dumps({'fn': fn, 'payload': payload or {}}).encode(), method='POST')
    return json.loads(urllib.request.urlopen(r).read())
oks = []
def check(name, cond, extra=''):
    oks.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else ' -> ' + str(extra)[:300]))
def saved(): return call('__eval', {'code': "Db.all(CONFIG.SHEETS.SAVED_WORDS).map(function(r){return {t:r.Text,c:r.Context,s:r.Skill}})"})
async def main():
    errs = []
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--disable-web-security'])
        for name, vp, sc, touch in [('m', {'width': 390, 'height': 844}, 2, True), ('pc', {'width': 1280, 'height': 850}, 1, False)]:
            un = 'opt' + name
            call('register', {'name': 'Opt Tester', 'username': un, 'password': '1'}); tok = call('login', {'username': un, 'password': '1'})['data']['token']
            call('saveOnboarding', {'token': tok, 'overall': 'B1', 'skills': {k: 'B1' for k in ('speaking', 'listening', 'reading', 'writing')}, 'goals': ['workplace']})
            pg = await (await b.new_context(viewport=vp, device_scale_factor=sc, has_touch=touch, is_mobile=touch)).new_page()
            pg.on('pageerror', lambda e: errs.append(str(e))); await pg.add_init_script(INJECT)
            await pg.goto((ROOT / 'preview.html').as_uri()); await pg.wait_for_timeout(800)
            await pg.fill('#form-login [name=username]', un); await pg.fill('#form-login [name=password]', '1'); await pg.click('#login-btn'); await pg.wait_for_timeout(2500)
            await pg.evaluate("Kelvin.state.settings.quickWords=false;document.querySelectorAll('.qw.on [data-action=\"qw-later\"]').forEach(b=>b.click())")
            # the fake AI only writes short options: every second question gets long ones, with a comma
            await pg.evaluate('''(()=>{const f=Kelvin.Api.call;Kelvin.Api.call=function(n,x){return f.apply(Kelvin.Api,arguments).then(r=>{if(n==='practiceStart'&&r.items)r.items.forEach((q,i)=>{if(i%2){q.stem='What is the text about?';q.options=q.options.map((o,j)=>'The manager postponed the meeting, so everyone could finish report number '+(j+1)+'.')}});return r})}})()''')
            await pg.evaluate("Kelvin.go('reading')"); await pg.wait_for_timeout(900); await pg.click('#pr-start'); await pg.wait_for_timeout(1200)
            kinds = set()
            for q in range(12):
                if not await pg.query_selector('#practice-card .opt'): break
                if await pg.is_visible('[data-action="pr-pane"][data-p="q"]'): await pg.click('.pane-tabs [data-p="q"]')
                if q == 0: check(name + ' | nothing extra before the answer', not await pg.query_selector('.opt-bm'))
                await pg.click('#practice-card .opt >> nth=0'); await pg.click('#pr-check'); await pg.wait_for_selector('[data-action="pr-next"]')
                if q == 0: check(name + ' | every option with letters has a button', await pg.evaluate("document.querySelectorAll('.opt-bm').length>=1"))
                if 'long' not in kinds and await pg.query_selector('.opt-bm[data-action="opt-words"]'):
                    kinds.add('long'); await pg.click('.opt-bm[data-action="opt-words"]')
                    ws = await pg.eval_on_selector_all('.opt-ws button', 'a=>a.map(x=>x.textContent)')
                    i = next(i for i in range(len(ws) - 1) if ws[i].isalpha() and ws[i + 1].strip('.').isalpha() and len(ws[i]) > 1 and len(ws[i + 1]) > 2)
                    await pg.click('.opt-ws button >> nth=%d' % i); await pg.click('.opt-ws button >> nth=%d' % (i + 1))
                    want = ws[i] + ' ' + ws[i + 1].strip('.'); lab = await pg.inner_text('.opt-go')
                    check(name + ' | two words make a phrase', want in lab, lab)
                    check(name + ' | no sideways scroll', await pg.evaluate('document.documentElement.scrollWidth<=innerWidth'))
                    await pg.locator('.opt-pick').scroll_into_view_if_needed(); await pg.screenshot(path=str(OUT / (name + '_long.png')))
                    await pg.click('.opt-go'); await pg.wait_for_timeout(500)
                    await pg.click('.opt-ws button:text-is("meeting,")'); await pg.click('.opt-ws button:text-is("so")')
                    check(name + ' | no phrase across a comma', '“so”' in await pg.inner_text('.opt-go'), await pg.inner_text('.opt-go'))
                    row = [r for r in saved() if r['t'] == want]; check(name + ' | phrase stored with its sentence', row and want in row[-1]['c'] and row[-1]['s'] == 'reading', saved())
                elif 'short' not in kinds and await pg.query_selector('.opt-bm[data-action="opt-save"]'):
                    kinds.add('short'); t = await pg.get_attribute('.opt-bm[data-action="opt-save"]', 'data-t')
                    await pg.click('.opt-bm[data-action="opt-save"]'); await pg.wait_for_timeout(500)
                    check(name + ' | short option saved in one tap', any(r['t'] == t for r in saved()) and await pg.query_selector('.opt-bm.saved'), t)
                    await pg.screenshot(path=str(OUT / (name + '_short.png')))
                await pg.click('[data-action="pr-next"]'); await pg.wait_for_timeout(400)
            print(name, 'reading kinds seen:', kinds); check(name + ' | short and long options both tested', kinds == {'short', 'long'}, kinds)
            # drills: a gap sentence, right option keeps the full sentence, wrong ones keep none
            await pg.evaluate("Kelvin.go('dashboard')"); await pg.wait_for_timeout(600); await pg.evaluate("Kelvin.go('reading')"); await pg.wait_for_timeout(900)
            await pg.click('#practice-card [data-action="dr-start"]'); await pg.wait_for_timeout(1500)
            await pg.click('.gx-opt >> nth=0'); await pg.click('[data-action="dr-pickcheck"]'); await pg.wait_for_timeout(400)
            d = await pg.evaluate("(()=>{const d=Kelvin.drill.state(),s=d.steps[d.i];return {q:s.q,ok:s.opts.map(o=>o.ok),t:s.opts.map(o=>o.t),c:[...document.querySelectorAll('.opt-sv')].map(r=>[r.querySelector('.gx-opt').textContent,r.querySelector('.opt-bm').dataset.c])}})()")
            right = d['t'][d['ok'].index(True)]
            check(name + ' | gap: only the right option has an example', d['c'] and all(bool(c) == (t == right) for t, c in d['c']), d)
            await pg.screenshot(path=str(OUT / (name + '_drill.png')))
            bm = await pg.query_selector('.opt-bm[data-action="opt-save"]')
            if bm: await bm.click(); await pg.wait_for_timeout(500); check(name + ' | drill option saved', await pg.query_selector('.opt-bm.saved'))
            # Words: "What does ... mean?" with long meanings
            call('__words'); await pg.evaluate("Kelvin.go('dashboard')"); await pg.wait_for_timeout(600)
            await pg.evaluate("Kelvin.words.state.t=null;Kelvin.go('words')"); await pg.wait_for_timeout(1800); await pg.click('[data-action="wd-learn"]'); await pg.wait_for_timeout(500)
            found = False
            for _ in range(20):
                pk = await pg.evaluate('Kelvin.words.peek()')
                if not pk: break
                if pk['t'] == 'meaning': found = True; break
                await pg.click('[data-action="wd-next"]'); await pg.wait_for_timeout(150)
            check(name + ' | Words: reached a meaning question', found)
            if found:
                await pg.evaluate('''(()=>{const r=Kelvin.words.state.run,T=['The tools, machines, and systems used to solve problems or complete tasks.','Recently created, acquired, or experienced for the first time.','Not clean and covered with mud, dust, or spots.','Having a lot of physical power or great strength.'];r.steps[r.i].opts.forEach((o,i)=>o.t=T[i])})()''')
                await pg.click('[data-action="wd-pick"][data-i="%d"]' % pk['correct']); await pg.wait_for_timeout(400)
                check(name + ' | Words: four save buttons after the answer', await pg.evaluate("document.querySelectorAll('#words-root .opt-bm').length===4"))
                await pg.click('#words-root .opt-bm >> nth=3'); await pg.click('.opt-ws button:text-is("physical")'); await pg.click('.opt-ws button:text-is("power")')
                await pg.wait_for_timeout(300); await pg.screenshot(path=str(OUT / (name + '_words.png')))
                await pg.click('.opt-go'); await pg.wait_for_timeout(600)
                row = [r for r in saved() if r['t'] == 'physical power']; check(name + ' | Words: phrase stored with its sentence', row and 'great strength' in row[-1]['c'], saved())
                check(name + ' | Words: the question is still open after saving', await pg.is_visible('#wd-go'))
                await pg.click('#wd-go'); await pg.wait_for_timeout(300); check(name + ' | Words: Continue works', await pg.evaluate('!!Kelvin.words.peek()'))
        await b.close()
    check('no page errors', not errs, errs[:5]); print('ALL PASSED' if all(oks) else str(oks.count(False)) + ' FAILED')
    return all(oks)
try: good = asyncio.run(main())
finally: srv.kill()
sys.exit(0 if good else 1)
