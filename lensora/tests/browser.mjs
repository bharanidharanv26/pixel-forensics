import {chromium, webkit} from 'playwright'
import assert from 'node:assert/strict'
import fs from 'node:fs/promises'

const target = process.env.STUDIO_URL || 'http://127.0.0.1:8080/'
for (const engine of [chromium,webkit]){
  const mobile = engine===webkit
  const browser = await engine.launch(mobile ? {} : {channel:process.env.CHROME_CHANNEL || 'chrome'})
  try {
    const page = await browser.newPage({viewport:{width:mobile?390:1366,height:mobile?844:768},
      isMobile:mobile,hasTouch:mobile,reducedMotion:'reduce',acceptDownloads:true})
    const errors = []
    page.on('pageerror', e=>errors.push(e.message))
    page.setDefaultTimeout(60000)
    const button = name=>page.getByRole('button',{name,exact:true})
    const click = name=>button(name).click()
    await page.goto(target)
    await button('Upload image').waitFor()
    assert.equal(await page.title(),'AI detector')
    assert.equal(await page.locator('.brand').innerText(),'AI detector')
    const credit = page.getByRole('link',{name:'Bharanidharan'})
    assert.equal(await credit.getAttribute('href'),'https://bharanidharanv26.vercel.app/')
    assert.equal(await credit.getAttribute('target'),'_blank')
    assert.match(await page.locator('footer').innerText(), /© \d{4} Bharanidharan\. All rights reserved\./)
    for (const name of ['Detect AI','Restore','Humanise']) assert(await button(name).isVisible())
    assert.equal(await page.locator('.outcome').count(),0)
    await page.evaluate(()=>document.fonts.ready)
    for (const width of mobile?[320,375,430,768,390]:[910,1024,1280,1440,1366]){
      await page.setViewportSize({width,height:mobile?844:768})
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
    }
    if (!mobile) {
      await click('Open on phone')
      await button('Enable phone access').waitFor()
      await click('Close')
    }
    await click('Dark mode')
    await click('Light mode')
    await click('How it works')
    await click('Close')
    let comparisons = 0
    await page.route('**/api/truthscan',route=>{
      comparisons++
      return route.fulfill({json:{label:'Likely a real photo',reason:'Example explanation.'}})
    })
    // The desktop exercises a configured provider. WebKit uses the local server directly.
    if (!mobile) await page.route('**/api/analyze',async route=>{
      const response = await route.fetch()
      const json = await response.json()
      await route.fulfill({response,json:{...json,canCompare:true}})
    },{times:1})
    await click('Try a sample')
    await page.locator('.findings').waitFor()
    assert.doesNotMatch(await page.locator('.detect').innerText(),/Smaug|Detectra|%|Inconclusive/)
    assert.equal(await page.locator('.outcome h2').innerText(),'Likely a real photo')
    assert.equal(await page.locator('.outcome .explanation h3').innerText(),'Why this result?')
    const explanation = await page.locator('.outcome .explanation p').innerText()
    assert(explanation.length > 20)
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),page.viewportSize().width)
    await click('Get a second opinion')
    const manual = mobile && await page.locator('dialog a').isVisible()
    if (manual) {
      assert.equal(await page.locator('dialog a').getAttribute('href'),'https://deepai.org/ai-image-detector')
      await click('Close')
    } else {
      await click('Keep image local')
      assert.equal(comparisons,0)
      await click('Get a second opinion')
      await click('Send image to TruthScan')
      await page.locator('.outcome .comparison').waitFor()
      assert.match(await page.locator('.outcome .comparison').innerText(),/Example explanation/)
    }
    assert.equal(comparisons,manual?0:1)
    await click('Expand image')
    await click('Zoom in')
    assert.equal(await button('Reset zoom').innerText(),'125%')
    await click('Reset zoom')
    await click('Exit fullscreen')
    await page.getByRole('switch').click()
    await page.locator('canvas').waitFor()
    await page.getByRole('switch').click()
    await click('View full report')
    assert.equal(await page.locator('.report .explanation p').innerText(),explanation)
    assert.equal(await page.locator('.report details').getAttribute('open'), null)
    await page.locator('.report summary').click()
    assert.match(await page.locator('.report details').innerText(),/Smaug AI score/)
    assert.match(await page.locator('.report details').innerText(),/Detectra AI score/)
    const report = page.waitForEvent('download')
    await click('Download report (.json)')
    const data = JSON.parse(await fs.readFile(await (await report).path(),'utf8'))
    assert.equal(Object.keys(data.cropScoresPercent).length,9)
    assert.equal(data.reason,explanation)
    assert.equal(data.truthScan?.reason,comparisons?'Example explanation.':undefined)
    await click('Close')
    await click('Remove image')
    const input = page.locator('input[type=file]')
    await input.setInputFiles({name:'invalid.jpg',mimeType:'image/jpeg',buffer:Buffer.from('bad file')})
    await page.getByRole('alert').waitFor()
    const action = mobile ? 'Humanise':'Restore'
    await click(action)
    await input.setInputFiles(`public/samples/${mobile?'portrait':'alpine-lake'}.jpg`)
    await page.locator('.edit').waitFor()
    if (mobile) {
      await page.locator('.range input').last().press('End')
    } else {
      await click('Remove an object')
      const area = page.locator('.brush')
      const pos = await area.boundingBox()
      await page.mouse.move(pos.x+.3*pos.width,pos.y+.74*pos.height)
      await page.mouse.down()
      await page.mouse.move(pos.x+.44*pos.width,pos.y+.74*pos.height,{steps:12})
      await page.mouse.up()
      assert.equal(await button('Undo stroke').isEnabled(),true)
      await click('Finish brushing')
    }
    await click(action+' image')
    await page.locator('.result').waitFor()
    if(mobile) assert.match(await page.locator('.result').innerText(),/applied to 1 face/)
    const divider = page.getByLabel('Before and after')
    await divider.press('ArrowRight')
    assert.equal(await divider.inputValue(),'51')
    const rect = await divider.boundingBox()
    const position = {x:rect.width*.25,y:rect.height*.5}
    if (mobile) await divider.tap({position})
    else await divider.click({position})
    assert(Math.abs(+await divider.inputValue()-25)<4)
    const download = page.waitForEvent('download')
    await click('Download PNG')
    const png = await fs.readFile(await (await download).path())
    assert.equal(png.readUInt32BE(16),1800)
    assert.equal(png.readUInt32BE(20),1125)
    assert(png.includes(Buffer.from(mobile?'with face restoration':'with inpainting')))
    await click('Adjust again')
    await click('Detect AI')
    await page.locator('.findings').waitFor()
    assert.doesNotMatch(await page.locator('.detect').innerText(),/Analysis incomplete|Smaug|Detectra|%/)
    await click('History')
    await click('Clear history')
    await click('Close')
    assert.deepEqual(errors,[])
    console.log(`${engine.name()} ${action} workflow passed`)
  } finally {await browser.close()}
}
