"""Real Lottie must retain source-relative images and segment filenames."""
import base64
import json
from tests.test_flade_lukning_e1_browser_katalog import vite_url, browser  # noqa: F401

def test_source_relative_images_and_segments(vite_url, browser):
 ctx=browser.new_context()
 try:
  page=ctx.new_page(); requests=[]; errors=[]
  page.on('request',lambda r:requests.append(r.url))
  page.on('pageerror',lambda e:errors.append(str(e)))
  data={'v':'5.12.2','fr':30,'ip':0,'op':30,'w':100,'h':100,'layers':[],
        'assets':[{'id':'image0','w':1,'h':1,'u':'images/','p':'pixel.png','e':0}],
        'segments':[{'time':0}]}
  page.route('**/lottie-test/animation.json',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps(data)))
  page.route('**/lottie-test/animation_0.json',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'op':60,'layers':[],'assets':[]})))
  page.route('**/lottie-test/images/pixel.png',lambda r:r.fulfill(status=200,content_type='image/png',body=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0+YAAAAASUVORK5CYII=')))
  page.goto(vite_url+'/flade-katalog-proeve.html',wait_until='networkidle')
  react_url=next(r for r in requests if '/vite-cache/deps/react.js?' in r)
  client_url=next(r for r in requests if '/vite-cache/deps/react-dom_client.js?' in r)
  page.evaluate('''async({reactUrl,clientUrl})=>{
   const {default:React}=await import(reactUrl);
   const {default:client}=await import(clientUrl);
   const {LottieFlade}=await import('/src/components/rich/NativeMedia.tsx');
   const el=document.createElement('div');document.body.appendChild(el);
   client.createRoot(el).render(React.createElement(LottieFlade,{spec:{type:'lottie',title:'Asset regression',src:'/lottie-test/animation.json',loop:false}}));
  }''',{'reactUrl':react_url,'clientUrl':client_url})
  page.wait_for_timeout(500)
  assert vite_url+'/lottie-test/images/pixel.png' in requests, {'requests':[r for r in requests if any(x in r for x in ['lottie','pixel','react.js','react-dom_client'])], 'errors':errors}
  assert vite_url+'/lottie-test/animation_0.json' in requests
  assert errors == []
 finally:ctx.close()
