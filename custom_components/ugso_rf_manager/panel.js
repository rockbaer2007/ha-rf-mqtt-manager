/* Local native web component. No CDN, raw HTML from MQTT, or MQTT publication. */
class UGSORFManager extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: 'open'});
    this.images = new Map();
    this.refreshing = false;
    this.selectedCodes = new Map();
  }
  set hass(value) {
    this._hass = value;
    if (!this.started && this.isConnected) this.start();
  }
  connectedCallback() { if (this._hass && !this.started) this.start(); }
  disconnectedCallback() { clearInterval(this.timer); this.started = false; }
  async call(action, data = {}) {
    return this._hass.callWS({type:'ugso_rf_manager/command', action, data});
  }
  async start() {
    this.started = true;
    this.shadowRoot.innerHTML = `<style>
      :host{display:block;color:var(--primary-text-color);font:14px var(--paper-font-body1_-_font-family,Arial,sans-serif);height:100%;overflow:auto;background:var(--primary-background-color)}
      *{box-sizing:border-box}main{max-width:1300px;padding:20px;margin:auto}header,.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}header{justify-content:space-between}h1{font-size:23px;margin:0}h2{font-size:18px;margin:0 0 14px}h3{margin:0 0 8px}section{border:1px solid var(--divider-color,#555);border-radius:12px;padding:18px;margin:18px 0;background:var(--card-background-color)}button,input,select{font:inherit;border:1px solid var(--divider-color,#777);border-radius:6px;padding:9px;color:var(--primary-text-color);background:var(--secondary-background-color)}button{cursor:pointer;min-height:38px}button:hover{border-color:var(--primary-color)}button:disabled{opacity:.5;cursor:default}input,select{width:100%;min-width:0}label{display:grid;gap:6px}form{display:grid;gap:14px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}.card{border:1px solid var(--divider-color,#555);border-radius:8px;padding:14px;min-width:0;overflow-wrap:anywhere}.muted{color:var(--secondary-text-color);font-size:13px}#notice{white-space:pre-wrap;min-height:24px;padding-top:12px}.error{color:var(--error-color,#e55)}.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:12px}.thumb{width:100%;height:100px;object-fit:contain;background:var(--secondary-background-color)}.selected{outline:3px solid var(--primary-color)}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:8px;border-bottom:1px solid var(--divider-color);overflow-wrap:anywhere}dialog{color:var(--primary-text-color);background:var(--card-background-color,#222);border:1px solid var(--divider-color);border-radius:12px;max-width:760px;width:calc(100% - 24px);max-height:90vh;overflow:auto}dialog::backdrop{background:#0009}.scroll{overflow-x:auto}.actions{display:flex;gap:8px;flex-wrap:wrap}.actions button{min-width:110px}.pic{height:80px;width:90px;object-fit:contain;float:right}small{display:block;margin-top:8px}
    </style><main><header><h1>RF MQTT Manager</h1><div class="actions"><button id="refresh">Neu laden</button><button id="new-source">Quelle hinzufügen</button></div></header>
    <div id="notice" role="status" aria-live="polite"></div>
    <section><h2>MQTT-Quellen</h2><p class="muted">Nur Empfang. Jede Quelle hat ihr eigenes Topic und ihre Datenpfade. Standardmäßig bleiben Codes nach Quelle und Geräte-Topic getrennt. Mehrquellenempfang ist pro Gerät ausdrücklich wählbar.</p><div id="sources" class="grid"></div></section>
    <section><h2>Geräte</h2><div class="actions"><button id="new-device">Gerät anlegen</button></div><p class="muted">Taster: Impuls, Tastendruck-Ereignis, Gerätebild und optional Bewegung. Öffnungskontakte: ein gemeinsamer Tür-/Fenster-Binärsensor ohne Rücksetztimer und die Bildfunktion. Vorhandene Geräte bleiben erhalten.</p><div id="devices" class="grid"></div></section>
    <section><h2>Anlernen</h2><p class="muted">Anlernzeit unter „Quelle bearbeiten“ einstellen (1–600 Sekunden), dann Anlernen starten. „Manuell ein“ läuft bis zum Stoppen, höchstens 10 Minuten. Es werden nur Code, Topic und Zeit vorübergehend angezeigt. Retained-Nachrichten werden ignoriert.</p><div id="recent" class="scroll"></div></section>
    <section><h2>Bildergalerie</h2><p class="muted">Vorhandene Bilder wiederverwenden. Identische Dateien werden anhand ihres Inhalts erkannt. PNG, JPEG oder WebP, höchstens 2 MB. Keine externen Bildabrufe.</p><label>Neues Bild hochladen<input id="upload" type="file" accept="image/png,image/jpeg,image/webp"></label><p id="gallery-count"></p><div id="gallery" class="gallery"></div></section>
    <p id="version" class="muted"></p><dialog id="dialog"></dialog></main>`;
    this.shadowRoot.querySelector('#refresh').onclick = () => this.run(() => this.reload());
    this.shadowRoot.querySelector('#new-source').onclick = () => this.sourceForm();
    this.shadowRoot.querySelector('#new-device').onclick = () => this.deviceForm();
    this.shadowRoot.querySelector('#upload').onchange = e => this.run(() => this.upload(e.target.files[0]));
    await this.run(() => this.reload());
    this.timer = setInterval(() => this.poll(), 2000);
  }
  el(tag, text, cls) { const e=document.createElement(tag); if(text!==undefined)e.textContent=text; if(cls)e.className=cls; return e; }
  button(text, fn) { const b=this.el('button',text); b.type='button'; b.onclick=()=>this.run(fn); return b; }
  notice(message,error=false){const e=this.shadowRoot.querySelector('#notice');if(e){e.textContent=message;e.className=error?'error':'';}}
  async run(fn){try{await fn();}catch(e){this.notice(e.message||String(e),true);}}
  connectionRestored(){const notice=this.shadowRoot.querySelector('#notice');if(notice?.textContent==='Verbindung unterbrochen; erneuter Versuch folgt.')this.notice('Verbindung wiederhergestellt.');}
  async reload(){this.state=await this.call('state');this.render();this.renderRecent();this.connectionRestored();}
  async poll(){if(this.refreshing||!this.isConnected||document.hidden)return;this.refreshing=true;try{const s=await this.call('state');this.state={...this.state,recent:s.recent,sources:s.sources};this.renderRecent();this.connectionRestored();}catch(e){this.notice('Verbindung unterbrochen; erneuter Versuch folgt.',true);}finally{this.refreshing=false;}}
  async picture(uid,img){if(!uid)return;try{let image=this.images.get(uid);if(!image){image=await this.call('image_get',{id:uid});this.images.set(uid,image);}img.src=`data:${image.mime};base64,${image.data}`;}catch(e){img.alt='Bild nicht verfügbar';}}
  render(){
    const root=this.shadowRoot;
    root.querySelector('#version').textContent=`Version ${this.state.version} · Verwaltung nur für Administratoren`;
    const sources=root.querySelector('#sources');sources.replaceChildren();
    for(const s of this.state.sources){const c=this.el('div',undefined,'card');c.append(this.el('h3',s.name),this.el('p',s.topic),this.el('p',`Code: ${s.code_path} · Zeit: ${s.time_path||'Empfangszeit'}`,'muted'));const a=this.el('div',undefined,'actions');a.append(this.button('Bearbeiten',()=>this.sourceForm(s)),this.button(`${s.learn_seconds??60} s anlernen`,async()=>{const result=await this.call('learn',{source_id:s.id});await this.reload();this.notice(`${s.name}: Anlernen für ${result.seconds} Sekunden gestartet.`);}),this.button('Manuell ein (max. 10 min)',async()=>{await this.call('learn',{source_id:s.id,manual:true});await this.reload();this.notice(`${s.name}: Manuelles Anlernen gestartet, automatische Abschaltung nach 10 Minuten.`);}),this.button('Anlernen stoppen',async()=>{await this.call('learn',{source_id:s.id,enabled:false});await this.reload();this.notice(`${s.name}: Anlernen beendet.`);}));c.append(a);sources.append(c);}
    if(!this.state.sources.length)sources.append(this.el('p','Noch keine Quelle. Über „Quelle hinzufügen“ eine MQTT-Bridge anlegen.'));
    const devices=root.querySelector('#devices');devices.replaceChildren();
    for(const d of this.state.devices){const c=this.el('div',undefined,'card');if(d.image){const img=this.el('img',undefined,'pic');img.alt=d.name;c.append(img);this.picture(d.image,img);}c.append(this.el('h3',d.name),this.el('p',`${this.state.sources.find(s=>s.id===d.source_id)?.name||'Quelle'} · ${d.topic}`,'muted'),this.el('p',`Codes: ${d.codes.join(', ')}`),this.el('p',d.kind==='contact'?`Offen: ${d.open_code} · Geschlossen: ${d.closed_code}`:`Impuls ${d.pulse} s · Entprellung ${d.debounce} s`,'muted'),this.el('p',d.kind==='contact'?`${d.contact_class==='door'?'Tür':'Fenster'} · Zustand bleibt erhalten, kein Rücksetztimer`:(d.motion_enabled?`Bewegung: ${d.motion_duration??10} s nach letzter Meldung`:'Bewegungserkennung ausgeschaltet'),'muted'));const a=this.el('div',undefined,'actions');a.append(this.button('Bearbeiten',()=>this.deviceForm(d)),this.button('Entfernen',async()=>{if(!confirm(`„${d.name}“ mit seinen Entitäten entfernen? Vorhandene Automationen vorher prüfen.`))return;await this.call('device_delete',{id:d.id,confirm:true});await this.reload();}));if(d.multi_source)c.append(this.el('p',`Mehrquellenempfang: ${(d.receivers||[]).map(r=>`${this.state.sources.find(s=>s.id===r.source_id)?.name||'Zusatzquelle'} · ${r.topic}`).join('; ')}`,'muted'));c.append(a);devices.append(c);}
    const gallery=root.querySelector('#gallery');gallery.replaceChildren();root.querySelector('#gallery-count').textContent=`${this.state.images.length} gespeicherte Bilder`;
    for(const image of this.state.images){const c=this.el('div',undefined,'card');const img=this.el('img',undefined,'thumb');img.alt=image.name;c.append(img,this.el('p',image.name),this.el('small',image.used_by.length?`Verwendet von: ${image.used_by.join(', ')}`:'Nicht verwendet'));const remove=this.button('Bild löschen',async()=>{if(!confirm(`Unverwendetes Bild „${image.name}“ löschen?`))return;await this.call('image_delete',{id:image.id,confirm:true});this.images.delete(image.id);await this.reload();});remove.disabled=!!image.used_by.length;c.append(remove);gallery.append(c);this.picture(image.id,img);}
  }
  packetKey(packet){return JSON.stringify([packet.source_id,packet.topic,packet.code]);}
  selectedPackets(){return [...this.selectedCodes.values()];}
  takeSelection(){
    const packets=this.selectedPackets();
    if(packets.length===1){const p=packets[0];this.deviceForm({source_id:p.source_id,topic:p.topic,codes:[p.code]});return;}
    if(packets.length!==2)throw Error('Einen Code oder genau zwei verschiedene Codes auswählen.');
    const [a,b]=packets;
    if(a.source_id!==b.source_id||a.topic!==b.topic)throw Error('Offen und geschlossen müssen zur selben Quelle und demselben Topic gehören.');
    this.contactForm({kind:'contact',source_id:a.source_id,topic:a.topic,codes:[a.code,b.code]});
  }
  renderRecent(){
    const target=this.shadowRoot.querySelector('#recent');if(!target)return;target.replaceChildren();
    const unique=new Map();for(const p of this.state.recent){const key=this.packetKey(p);if(!unique.has(key))unique.set(key,p);}
    for(const key of this.selectedCodes.keys())if(!unique.has(key))this.selectedCodes.delete(key);
    const active=this.state.sources.filter(s=>s.learning);
    target.append(this.el('p',active.length?`Anlernen aktiv: ${active.map(s=>`${s.name} (${s.learn_manual?'manuell, ':''}noch ${s.learn_remaining??0} s)`).join(', ')}`:'Anlernen ist ausgeschaltet.','muted'));
    const actions=this.el('div',undefined,'actions');
    const take=this.button(`Auswahl übernehmen (${this.selectedCodes.size})`,()=>this.takeSelection());take.disabled=this.selectedCodes.size<1||this.selectedCodes.size>2;
    actions.append(take,this.button('Auswahl aufheben',()=>{this.selectedCodes.clear();this.renderRecent();}));target.append(actions);
    target.append(this.el('p','Ein Code: Taster. Zwei verschiedene Codes derselben Quelle und desselben Topics: Offen/Geschlossen zuordnen. Wiederholungen werden je Code zusammengefasst.','muted'));
    const table=this.el('table');const head=this.el('tr');for(const name of ['Auswahl','Quelle / Topic','Code','Empfangszeit',''])head.append(this.el('th',name));table.append(head);
    for(const [key,p] of [...unique].slice(0,30)){
      const tr=this.el('tr');const select=this.el('td');const checkbox=this.el('input');checkbox.type='checkbox';checkbox.style.width='auto';checkbox.checked=this.selectedCodes.has(key);checkbox.setAttribute('aria-label',`Code ${p.code} auswählen`);
      checkbox.onchange=()=>{if(checkbox.checked)this.selectedCodes.set(key,p);else this.selectedCodes.delete(key);this.renderRecent();};select.append(checkbox);
      tr.append(select,this.el('td',`${this.state.sources.find(s=>s.id===p.source_id)?.name||p.source_id}\n${p.topic}`),this.el('td',p.code),this.el('td',new Date(p.received_at).toLocaleTimeString()));
      const td=this.el('td');td.append(this.button('Übernehmen',()=>this.deviceForm({source_id:p.source_id,topic:p.topic,codes:[p.code]})));tr.append(td);table.append(tr);
    }
    target.append(table);
  }
  contactForm(device={}){
    const codes=[...new Set(device.codes||[])];if(codes.length!==2)throw Error('Genau zwei verschiedene Codes auswählen.');
    const {dialog,form}=this.form(device.id?'Öffnungskontakt bearbeiten':'Offen/Geschlossen zuordnen');
    const name=this.field(form,'Kontaktname',device.name||'');name.required=true;
    form.append(this.el('p',`${this.state.sources.find(s=>s.id===device.source_id)?.name||'Quelle'} · ${device.topic}`,'muted'));
    const options=codes.map(c=>[c,c]);
    const opened=this.select(form,'Code für OFFEN',options,device.open_code||codes[0]);
    const closed=this.select(form,'Code für GESCHLOSSEN',options,device.closed_code||codes[1]);
    opened.onchange=()=>{closed.value=codes.find(c=>c!==opened.value);};closed.onchange=()=>{opened.value=codes.find(c=>c!==closed.value);};
    const contactClass=this.select(form,'Kontaktart',[['window','Fenster'],['door','Tür']],device.contact_class||'window');
    const receivers=this.receiverFields(form,device);
    const image=this.select(form,'Gerätebild',[['','Ohne Bild'],...this.state.images.map(i=>[i.id,i.name])],device.image||'');
    form.append(this.el('p','Ein gemeinsamer Kontakt: offen bleibt offen, geschlossen bleibt geschlossen. Kein Rücksetztimer. Bis zur ersten Meldung ist der Zustand unbekannt. Nach Neustart wird der letzte bekannte Zustand wiederhergestellt; eine zwischenzeitliche Funkmeldung kann nicht nachträglich erkannt werden.','muted'));
    form.append(this.el('p','Vorhandene Einzelgeräte und Entitäts-IDs bleiben erhalten. Sie werden weder gelöscht noch umgestellt. Die neue Kontaktentität ist zusätzlich.','muted'));
    this.controls(form,dialog,async()=>{
      if(opened.value===closed.value)throw Error('Offen und geschlossen benötigen verschiedene Codes.');
      await this.call('device_save',{...(device.id?{id:device.id}:{}),kind:'contact',name:name.value,source_id:device.source_id,topic:device.topic,codes,open_code:opened.value,closed_code:closed.value,contact_class:contactClass.value,image:image.value,...receivers()});
      this.selectedCodes.clear();
    });dialog.showModal();
  }
  form(title){const dialog=this.shadowRoot.querySelector('#dialog');dialog.replaceChildren(this.el('h2',title));const form=this.el('form');dialog.append(form);return{dialog,form};}
  field(form,label,value,type='text'){const l=this.el('label',label);const input=this.el('input');input.type=type;input.value=value??'';l.append(input);form.append(l);return input;}
  select(form,label,options,value){const l=this.el('label',label);const s=this.el('select');for(const [v,t] of options){const o=this.el('option',t);o.value=v;s.append(o);}s.value=value??options[0]?.[0]??'';l.append(s);form.append(l);return s;}
  controls(form,dialog,save){const a=this.el('div',undefined,'actions');const submit=this.el('button','Speichern');submit.type='submit';a.append(submit,this.button('Abbrechen',()=>dialog.close()));form.append(a);form.onsubmit=e=>{e.preventDefault();this.run(async()=>{submit.disabled=true;try{await save();dialog.close();await this.reload();this.notice('Gespeichert.');}finally{submit.disabled=false;}});};}
  sourceForm(source={}){const {dialog,form}=this.form(source.id?'MQTT-Quelle bearbeiten':'MQTT-Quelle hinzufügen');const name=this.field(form,'Name',source.name||'Funkquelle');const topic=this.field(form,'MQTT-Topic',source.topic||'tele/TasmotaBridge_433_2/RESULT');const path=this.field(form,'Code-Datenpfad',source.code_path||'RfReceived.Data');const time=this.field(form,'Zeit-Datenpfad (optional)',source.time_path??'Time');const duration=this.field(form,'Anlernzeit in Sekunden (1–600)',source.learn_seconds??60,'number');duration.min='1';duration.max='600';duration.step='1';duration.required=true;form.append(this.el('p','Mehrere Quellen sind möglich. + und # nur als MQTT-Platzhalter verwenden. Nach einer Topic-Änderung Geräte-Topics ebenfalls prüfen. Manuelles Anlernen endet immer spätestens nach 10 Minuten.','muted'));this.controls(form,dialog,()=>this.call('source_save',{...(source.id?{id:source.id}:{}),name:name.value,topic:topic.value,code_path:path.value,time_path:time.value,learn_seconds:Number(duration.value)}));dialog.showModal();}
  receiverFields(form,device,primary=()=>device.source_id){
    const label=this.el('label','Über mehrere Quellen empfangen');const enabled=this.el('input');enabled.type='checkbox';enabled.style.width='auto';enabled.checked=!!device.multi_source;label.append(enabled);form.append(label);
    const box=this.el('div',undefined,'card');form.append(box);
    const settings=new Map((device.receivers||[]).map(r=>[r.source_id,{selected:true,topic:r.topic}]));let rows=[];let duplicateWindow=device.duplicate_window??0.5;let windowField;
    const refresh=()=>{
      if(windowField)duplicateWindow=windowField.value;
      for(const row of rows)settings.set(row.source_id,{selected:row.check.checked,topic:row.topic.value});
      box.replaceChildren();box.hidden=!enabled.checked;rows=[];
      box.append(this.el('p','Zusätzliche Empfänger ausdrücklich auswählen. Gleiche Codes müssen denselben Sender bezeichnen. Die Hauptquelle muss weiterhin geladen bleiben.','muted'));
      for(const source of this.state.sources.filter(s=>s.id!==primary())){
        const saved=settings.get(source.id);const l=this.el('label',`Zusätzliche Quelle: ${source.name}`);const check=this.el('input');check.type='checkbox';check.style.width='auto';check.checked=!!saved?.selected;l.append(check);box.append(l);
        const topic=this.field(box,`Geräte-Topic für ${source.name}`,saved?.topic??(/[+#]/.test(source.topic)?'':source.topic));
        topic.required=true;topic.disabled=!enabled.checked||!check.checked;
        check.onchange=()=>{topic.disabled=!enabled.checked||!check.checked;};rows.push({source_id:source.id,check,topic});
      }
      windowField=this.field(box,'Dublettenfenster in Sekunden (0–10)',duplicateWindow,'number');windowField.min='0';windowField.max='10';windowField.step='0.1';windowField.required=true;windowField.disabled=!enabled.checked;
      box.append(this.el('p','Gleiche Codes verschiedener Empfänger innerhalb dieses Fensters werden zusammengefasst. 0 deaktiviert den Filter; bisheriger Standard: 0,5 s. Bei verzögerten Bridges sind z. B. 2,5 s sinnvoll. Noch aktive Impuls-/Bewegungstimer werden verlängert; bereits beendete werden durch Kopien nicht neu gestartet. Sehr schnelle gleiche Betätigungen über wechselnde Empfänger können zusammenfallen. Die Entprellung derselben Quelle bleibt separat.','muted'));
    };
    enabled.onchange=refresh;refresh();
    const read=()=>({multi_source:enabled.checked,receivers:enabled.checked?rows.filter(r=>r.check.checked).map(r=>({source_id:r.source_id,topic:r.topic.value})):[],duplicate_window:Number(windowField.value)});read.refresh=refresh;return read;
  }
  deviceForm(device={}){
    if(device.kind==='contact'){this.contactForm(device);return;}
    if(!this.state.sources.length){this.notice('Zuerst eine Quelle anlegen.',true);return;}
    const {dialog,form}=this.form(device.id?'Funkgerät bearbeiten':'Funkgerät anlernen');
    const name=this.field(form,'Gerätename',device.name||'');
    const source=this.select(form,'MQTT-Quelle',this.state.sources.map(s=>[s.id,s.name]),device.source_id);source.disabled=!!device.id;
    const topic=this.field(form,'Konkretes Geräte-Topic',device.topic||this.state.sources[0].topic);
    const receivers=this.receiverFields(form,device,()=>source.value);source.onchange=receivers.refresh;
    const codes=this.field(form,'Codes (durch Komma getrennt)',device.codes?.join(', ')||'');
    const pulse=this.field(form,'Impulsdauer in Sekunden',device.pulse??0.5,'number');pulse.min='0.05';pulse.max='60';pulse.step='0.05';
    const debounce=this.field(form,'Entprellzeit in Sekunden (0 = jedes Paket)',device.debounce??0.15,'number');debounce.min='0';debounce.max='5';debounce.step='0.05';
    const motionLabel=this.el('label','Bewegungserkennung aktivieren');
    const motion=this.el('input');motion.type='checkbox';motion.checked=device.motion_enabled??false;motion.style.width='auto';motionLabel.append(motion);form.append(motionLabel);
    const motionDuration=this.field(form,'Bewegung frei nach letzter Meldung (Sekunden)',device.motion_duration??10,'number');motionDuration.min='0.5';motionDuration.max='3600';motionDuration.step='0.5';
    form.append(this.el('p','Der zusätzliche Bewegungs-Binärsensor ist für Automationen nutzbar. Neue passende Funkmeldungen starten seine Rücksetzzeit erneut; der kurze Impuls bleibt unabhängig.','muted'));
    const icon=this.field(form,'HA-Icon',device.icon||'mdi:gesture-tap-button');let imageId=device.image||'';
    const gallery=this.el('div',undefined,'gallery');form.append(this.el('p','Vorhandenes Gerätebild auswählen'),gallery);
    const none=this.button('Ohne Bild',()=>{imageId='';for(const el of gallery.children)el.classList.remove('selected');none.classList.add('selected');});if(!imageId)none.classList.add('selected');gallery.append(none);
    for(const image of this.state.images){const b=this.button('',()=>{imageId=image.id;for(const el of gallery.children)el.classList.remove('selected');b.classList.add('selected');});const img=this.el('img',undefined,'thumb');img.alt=image.name;b.append(img,this.el('span',image.name));if(imageId===image.id)b.classList.add('selected');gallery.append(b);this.picture(image.id,img);}
    form.append(this.el('p','Neue Bilder vorher in der zentralen Galerie hochladen. Mehrere Codes eines Geräts lösen denselben Taster aus.','muted'));
    this.controls(form,dialog,()=>this.call('device_save',{...(device.id?{id:device.id}:{}),name:name.value,source_id:source.value,topic:topic.value,codes:codes.value.split(',').map(c=>c.trim()).filter(Boolean),pulse:Number(pulse.value),debounce:Number(debounce.value),motion_enabled:motion.checked,motion_duration:Number(motionDuration.value),icon:icon.value,image:imageId,...receivers()}));dialog.showModal();
  }
  async upload(file){if(!file)return;if(file.size>2*1024*1024)throw Error('Das Bild darf höchstens 2 MB groß sein.');const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});const r=await this.call('image_upload',{name:file.name,data});await this.reload();this.notice(r.duplicate?'Dieses Bild ist bereits vorhanden. Die vorhandene Datei wird wiederverwendet.':'Bild gespeichert und für alle Geräte auswählbar.');this.shadowRoot.querySelector('#upload').value='';}
}
if(!customElements.get('ugso-rf-manager'))customElements.define('ugso-rf-manager',UGSORFManager);
