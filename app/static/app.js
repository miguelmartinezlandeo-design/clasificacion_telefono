const $ = (selector, root = document) => root.querySelector(selector);
const stateCodes = "AK AL AR AZ CA CO CT DE FL GA HI IA ID IL IN KS KY LA MA MD ME MI MN MO MS MT NC ND NE NH NJ NM NV NY OH OK OR PA RI SC SD TN TX UT VA VT WA WI WV WY".split(" ");

const icon = `<span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none"><path d="M4 17.5h2.5l2.2-5.8 3.2 8 2.5-6.1 1.8 3.9H20" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/><path d="M4 7.5h16" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" opacity=".8"/></svg></span>`;
const brand = `<a class="brand" href="/" aria-label="ClienteAlerta, inicio">${icon}<span>Cliente<em>Alerta</em></span></a>`;

function layout(content, page) {
  const active = page === "home" ? "/" : page === "analysis" ? "/analisis" : "/estadisticas";
  return `
    <header class="topbar"><div class="shell topbar-inner">
      ${brand}
      <button class="menu-toggle" aria-label="Abrir menú" aria-expanded="false">☰</button>
      <nav class="nav" aria-label="Navegación principal">
        <a class="${active === "/" ? "active" : ""}" href="/">Inicio</a>
        <a class="${active === "/analisis" ? "active" : ""}" href="/analisis">Análisis de clientes</a>
        <a class="${active === "/estadisticas" ? "active" : ""}" href="/estadisticas">Estadísticas</a>
        <a class="btn btn-primary btn-small nav-cta" href="/estadisticas">Probar demo <span>↗</span></a>
      </nav>
    </div></header>
    ${content}
    <footer class="footer"><div class="shell footer-inner">
      <div>${brand}<small>Una demo para explorar señales de abandono.</small></div>
      <small>Los ejemplos usan datos sintéticos. Las puntuaciones no predicen cuándo ocurrirá una baja.</small>
    </div></footer>`;
}

function homePage() {
  return `
    <main>
      <section class="hero"><div class="shell hero-grid">
        <div class="hero-copy">
          <span class="eyebrow"><span class="dot"></span> DEMO DE ANALÍTICA DE CLIENTES</span>
          <h1>Anticípate al <span class="gradient-text">abandono</span> de clientes</h1>
          <p class="lead">Explora señales de riesgo en tus datos telefónicos y descubre cuántos clientes podrían necesitar atención.</p>
          <div class="hero-actions">
            <a class="btn btn-primary" href="/analisis">Cargar Excel <span>↗</span></a>
            <a class="btn btn-outline" href="/estadisticas">Probar demo <span>→</span></a>
          </div>
          <div class="trust-note"><span>✦</span> Empieza con datos ficticios; no necesitas preparar una cuenta.</div>
        </div>
        <div class="preview-card">
          <div class="preview-head">
            <div><h3>Vista previa del análisis</h3><p>Clasificación general de riesgo</p></div>
            <span class="demo-pill">DATOS DE DEMO</span>
          </div>
          <div class="metric-grid">
            <div class="metric"><div class="metric-label">Puntuación media*</div><div class="metric-value" id="home-avg">—</div><div class="metric-sub">score medio del modelo</div></div>
            <div class="metric"><div class="metric-label">Clientes en riesgo alto</div><div class="metric-value orange" id="home-high">—</div><div class="metric-sub" id="home-high-pct">calculando demo</div></div>
            <div class="metric"><div class="metric-label">Periodo</div><div class="metric-value" style="font-size:16px;margin-top:12px">General</div><div class="metric-sub">sin plazo asociado</div></div>
          </div>
          <div class="chart-title"><strong>Clientes por nivel de riesgo</strong><span id="home-total">— clientes de ejemplo</span></div>
          <div class="mini-bars" id="home-bars">
            <div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div>
          </div>
          <p class="disclaimer">*La puntuación procede de un modelo de demostración. No representa una predicción temporal ni una garantía de baja.</p>
        </div>
      </div></section>
      <section class="section section-white"><div class="shell">
        <div class="section-head">
          <span class="eyebrow"><span class="dot"></span> ASÍ DE SENCILLO</span>
          <h2>De los datos a una decisión más clara</h2>
          <p>Un recorrido corto para probar el modelo y explorar la distribución de riesgo.</p>
        </div>
        <div class="steps">
          <article class="step-card"><div class="step-number">01</div><h3>Carga tus datos</h3><p>Importa un Excel compatible o introduce los datos de un cliente en el formulario.</p></article>
          <article class="step-card"><div class="step-number">02</div><h3>Analiza el riesgo</h3><p>El modelo asigna una puntuación y la organiza en niveles bajo, medio o alto.</p></article>
          <article class="step-card"><div class="step-number">03</div><h3>Consulta el resumen</h3><p>Consulta cantidades y porcentajes por nivel, además del riesgo individual si cargas datos manualmente.</p></article>
        </div>
      </div></section>
    </main>`;
}

function field(name, label, type = "number", value = "", step = "1") {
  return `<div class="field"><label for="${name}">${label}</label><input id="${name}" name="${name}" type="${type}" value="${value}" ${type === "number" ? `min="0" step="${step}" required` : "required"} /></div>`;
}
function selectField(name, label, options) {
  return `<div class="field"><label for="${name}">${label}</label><select id="${name}" name="${name}" required>${options}</select></div>`;
}

function analysisPage() {
  const states = stateCodes.map((code) => `<option value="${code}" ${code === "CA" ? "selected" : ""}>${code}</option>`).join("");
  return `
    <main class="page-main"><div class="shell">
      <div class="page-title"><span class="eyebrow"><span class="dot"></span> ANÁLISIS DE CLIENTES</span><h1>Elige cómo empezar</h1><p>Carga varios registros desde Excel o prueba el formulario con un cliente.</p></div>
      <div class="cards-two">
        <section class="choice-card">
          <div class="choice-icon">↥</div><h2>Importar archivo</h2>
          <p>Importa perfiles completos para guardarlos en SQLite o analiza filas temporales con las variables del modelo.</p>
          <div class="upload-zone"><input type="file" id="file-input" accept=".xlsx,.csv" aria-label="Seleccionar archivo Excel o CSV" /><div class="upload-help">Máximo 10 MB.<br><a href="/api/template">Descargar plantilla Excel para clientes</a> · <a href="/api/sample">CSV de ejemplo del modelo</a></div></div>
          <button class="btn btn-primary" id="upload-button" style="margin-top:16px">Analizar archivo <span>→</span></button>
        </section>
        <section class="choice-card">
          <div class="choice-icon orange">✎</div><h2>Introducir un cliente</h2>
          <p>Completa sus datos para ver una puntuación individual de riesgo.</p>
          <a class="btn btn-outline" href="#manual-form">Abrir formulario <span>↓</span></a>
        </section>
      </div>
      <div class="notice"><strong>Guardado en SQLite:</strong> para crear una ficha necesitas nombre, apellidos, teléfono y correo. El número de cliente es opcional. Si faltan datos personales, la fila se analiza temporalmente. El modelo calcula riesgo general, sin plazo de baja.</div>
      <form class="form-panel" id="manual-form">
        <h2>Nuevo cliente</h2><p>Se guardará la ficha, los datos de servicio y la puntuación.</p>
        <div class="form-groups">
          <section class="form-group form-group-wide"><h3>Identidad y contacto</h3><div class="fields identity-fields">
            ${field("first_name","Nombre","text")}
            ${field("last_name","Apellidos","text")}
            ${field("phone","Teléfono","tel")}
            ${field("email","Correo electrónico","email")}
            <div class="field"><label for="company_customer_number">Número de cliente (opcional)</label><input id="company_customer_number" name="company_customer_number" type="text" maxlength="80" /></div>
          </div></section>
          <section class="form-group"><h3>Datos del cliente</h3><div class="fields">
            ${field("account_length","Antigüedad de la cuenta (meses)","number","120")}
            ${selectField("state","Estado",states)}
            ${selectField("international_plan","Plan internacional",'<option value="no" selected>No</option><option value="yes">Sí</option>')}
            ${selectField("voice_mail_plan","Plan de buzón de voz",'<option value="no" selected>No</option><option value="yes">Sí</option>')}
            ${field("number_vmail_messages","Mensajes de voz","number","0")}
          </div></section>
          <section class="form-group"><h3>Uso del servicio</h3><div class="fields">
            ${field("total_day_minutes","Minutos de día","number","180","0.1")}
            ${field("total_day_calls","Llamadas de día","number","100")}
            ${field("total_eve_minutes","Minutos de tarde","number","200","0.1")}
            ${field("total_eve_calls","Llamadas de tarde","number","100")}
            ${field("total_night_minutes","Minutos de noche","number","200","0.1")}
            ${field("total_night_calls","Llamadas de noche","number","100")}
            ${field("total_intl_minutes","Minutos internacionales","number","10","0.1")}
            ${field("total_intl_calls","Llamadas internacionales","number","4")}
          </div></section>
          <section class="form-group"><h3>Atención al cliente</h3><div class="fields">
            ${field("customer_service_calls","Llamadas a atención al cliente","number","1")}
          </div></section>
        </div>
        <div class="form-actions"><button class="btn btn-outline btn-small" id="add-client" type="button">＋ Añadir este cliente</button><button class="btn btn-primary" type="submit">Calcular riesgo <span>→</span></button><span class="form-message" id="form-message" role="status"></span></div><div class="queue-row"><span id="queue-count">0 clientes añadidos</span><button class="btn btn-outline btn-small" id="analyze-queue" type="button" hidden>Analizar lista</button></div><div id="queue-preview" class="queue-preview"></div>
      </form>
    </div></main>`;
}

function statsPage() {
  return `
    <main class="page-main"><div class="shell">
      <div class="page-title"><span class="eyebrow"><span class="dot"></span> ESTADÍSTICAS</span><h1>Riesgo de abandono</h1><p>Resumen de clientes analizados, agrupados por nivel de riesgo general.</p></div>
      <div class="notice"><strong>Sin horizonte temporal:</strong> el modelo clasifica el riesgo general de abandono; no estima si la baja ocurrirá en 1, 3 o 6 meses. Los niveles se basan en puntuaciones y sus cortes son provisionales.</div>
      <section class="summary-grid" id="summary-grid">
        <div class="summary-tile"><span>Clientes analizados</span><strong>—</strong><small>cargando resultados</small></div>
        <div class="summary-tile high"><span>Riesgo alto</span><strong>—</strong><small>— % del total</small></div>
        <div class="summary-tile"><span>Puntuación media</span><strong>—</strong><small>no es una tasa futura</small></div>
      </section>
      <section class="panel">
        <div class="panel-head"><div><h2>Clientes por nivel</h2><p id="chart-subtitle">Distribución del conjunto de demostración</p></div><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><button class="btn btn-outline btn-small" id="view-global-button" type="button" hidden>Ver cartera global</button><span class="demo-pill" id="source-pill">DATOS DE DEMO</span></div></div>
        <div class="bar-list" id="risk-bars"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>
        <div class="result-note" id="result-note">Pulsa un nivel para consultar las fichas guardadas en SQLite.</div>
      </section>
      <section class="panel customer-browser" id="customer-browser">
        <div class="panel-head"><div><h2>Buscar clientes</h2><p>Busca coincidencias y revisa el riesgo más reciente de cada ficha.</p></div></div>
        <form class="customer-search" id="customer-search-form">
          <div class="search-controls"><label for="search-field">Buscar por<select id="search-field" name="field">
            <option value="phone">Teléfono</option><option value="email">Correo</option><option value="first_name">Nombre</option><option value="last_name">Apellido</option><option value="company_customer_number">Número de cliente</option><option value="full_name">Nombre completo</option>
          </select></label><label for="customer-search">Texto de búsqueda<input id="customer-search" name="q" type="search" required maxlength="120" placeholder="Escribe una parte del dato…" /></label><button class="btn btn-primary btn-small" type="submit">Buscar</button></div>
        </form>
        <div id="group-summary" class="group-summary"></div><div id="customer-list" class="customer-list"><p class="empty-state">Busca un cliente para ver su ficha y riesgo.</p></div><div id="customer-pagination" class="customer-pagination" hidden></div>
      </section>
    </div></main>`;
}

function setSummary(summary) {
  try { sessionStorage.setItem("clientealerta-summary", JSON.stringify(summary)); } catch {}
}
function getSummary() {
  try { return JSON.parse(sessionStorage.getItem("clientealerta-summary") || "null"); } catch { return null; }
}
function clearSummary() {
  try { sessionStorage.removeItem("clientealerta-summary"); } catch {}
}
async function requestJson(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail=data.detail||"No se pudo completar la operación.";
    const error=new Error(typeof detail==="string"?detail:(detail.message||"Revisa los datos enviados."));
    error.detail=detail;
    throw error;
  }
  return data;
}
async function requestWithConfirmation(url,options,retry){
  try{return await requestJson(url,options);}catch(error){
    if(!error.detail||error.detail.code!=="MATCH_CONFIRMATION_REQUIRED")throw error;
    const matches=(error.detail.matches||[]).map(item=>"Fila "+item.row+": "+item.customer).join("\n");
    if(!window.confirm(error.detail.message+"\n\n"+matches))throw new Error("Actualización cancelada. No se guardó ningún cambio.");
    return retry();
  }
}
function renderMiniBars(summary) {
  const order = [["alto","Riesgo alto"],["medio","Riesgo medio"],["bajo","Riesgo bajo"]];
  return order.map(([key,label]) => {
    const item = summary.risk_distribution[key];
    return `<div class="mini-row ${key}"><label>${label.replace("Riesgo ","")}</label><div class="bar-track"><div class="bar-fill" style="--value:${item.percentage}%"></div></div><b>${item.percentage}%</b></div>`;
  }).join("");
}
function updateHome(summary) {
  $("#home-avg").textContent = `${summary.average_score}%`;
  $("#home-high").textContent = summary.high_risk_count.toLocaleString("es-ES");
  $("#home-high-pct").textContent = `${summary.high_risk_percentage}% del total`;
  $("#home-total").textContent = `${summary.total_clients.toLocaleString("es-ES")} clientes de ejemplo`;
  $("#home-bars").innerHTML = renderMiniBars(summary);
}
function displayError(message, target) {
  if (target) target.textContent = message;
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.setAttribute("role","alert");
  toast.textContent = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 4800);
}
function showStats(summary) {
  const distribution = summary.risk_distribution;
  const tiles = [
    ["Clientes analizados", summary.total_clients.toLocaleString("es-ES"), summary.source || "Registros procesados", ""],
    ["Riesgo alto", `${summary.high_risk_count.toLocaleString("es-ES")}`, `${summary.high_risk_percentage}% del total`, "high"],
    ["Puntuación media", `${summary.average_score}%`, "No representa un plazo futuro", ""],
  ];
  $("#summary-grid").innerHTML = tiles.map(([label,value,sub,extra]) => `<div class="summary-tile ${extra}"><span>${label}</span><strong>${value}</strong><small>${sub}</small></div>`).join("");
  const names = {alto:"Riesgo alto", medio:"Riesgo medio", bajo:"Riesgo bajo"};
  $("#risk-bars").innerHTML = ["alto","medio","bajo"].map((key) => {
    const item = distribution[key];
    return `<button class="bar-item ${key} risk-filter" data-risk="${key}" type="button"><span class="label">${names[key]}</span><span class="track"><span class="fill" style="width:${item.percentage}%"></span></span><span class="value">${item.count.toLocaleString("es-ES")} · ${item.percentage}%</span></button>`;
  }).join("");
  document.querySelectorAll(".risk-filter").forEach((button) => button.onclick = () => {
    document.querySelectorAll(".risk-filter").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    loadCustomers(button.dataset.risk,summary.analysis_id);
  });
  $("#chart-subtitle").textContent = summary.source || "Distribución del conjunto analizado";
  $("#source-pill").textContent = (summary.source || "").toLowerCase().includes("demo") ? "DATOS DE DEMO" : "ANÁLISIS";
  const globalButton = $("#view-global-button");
  if (globalButton) {
    const isSpecificAnalysis = summary.analysis_id !== null && summary.analysis_id !== undefined
      || Boolean(summary.source && !summary.source.includes("SQLite"));
    globalButton.hidden = !isSpecificAnalysis;
  }
  $("#result-note").textContent = summary.persistence_note || summary.time_horizon || "Riesgo general. El modelo no predice cuándo ocurrirá una baja.";
  const clientResults = summary.client_results || [];
  const resultsHost = $("#manual-client-results");
  if (resultsHost && clientResults.length) {
    resultsHost.innerHTML = `<section class="panel client-results"><div class="panel-head"><div><h2>Riesgo individual</h2><p>Clientes añadidos manualmente</p></div></div><div class="client-result-list">${clientResults.map((client) => `<div class="client-result"><span>Cliente ${client.client_number}</span><strong>${client.risk_score}%</strong><em class="risk-tag ${client.risk_level}">Riesgo ${client.risk_level}</em></div>`).join("")}</div></section>`;
  }
  if (summary.model_warning) displayError(summary.model_warning);
}

async function initHome() {
  try { updateHome(await requestJson("/api/demo")); }
  catch (error) {
    $("#home-bars").innerHTML = '<p class="form-message">La demo no está disponible. Comprueba que el servidor y el modelo estén activos.</p>';
    displayError(error.message);
  }
}


function safeText(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
let activeCustomerSearch=null;
let activeRiskFilter=null;
const PAGE_SIZE=10;
let lastCustomerResults=null;
let currentCustomerPage=1;

function renderCustomerStats(data){
  const dist=data.risk_distribution||{};
  const tiles=[
    ["Coincidencias",data.total_count||0],
    ["Activos",data.active_count||0],
    ["Bajas",data.churned_count||0],
    ["Con riesgo calculado",data.scored_active_count||0],
    ["Puntuación media",(data.average_score||0)+"%"]
  ];
  $("#group-summary").innerHTML="<div class=\"group-tiles\">"+tiles.map(([label,value])=>"<div class=\"group-tile\"><small>"+label+"</small><strong>"+value+"</strong></div>").join("")+"</div><div class=\"group-risk\">"+["alto","medio","bajo"].map(key=>"<span class=\"risk-tag "+key+"\">"+key+": "+((dist[key]||{}).count||0)+" ("+((dist[key]||{}).percentage||0)+"%)</span>").join("")+"</div><p class=\"group-footnote\">Riesgo calculado solo para activos con puntuación vigente. Activos pendientes de recalcular: "+(data.active_without_score_count||0)+".</p>";
}
function customerCard(customer){
  const risk=customer.risk_score===null||customer.risk_score===undefined?"Sin predicción vigente":customer.risk_score+"% · riesgo "+(customer.risk_level||"");
  const status=customer.status==="churned"?"Baja · "+(customer.churn_date||"sin fecha"):"Activo";
  const service=customer.service||{};
  const input=(key,label,type="number",step="1")=>"<label>"+label+"<input name=\""+key+"\" data-model-field=\"true\" type=\""+type+"\" value=\""+safeText(service[key]??"")+"\" "+(type==="number"?"min=\"0\" step=\""+step+"\" required":"required")+" /></label>";
  const options=(key,label)=>"<label>"+label+"<select name=\""+key+"\" data-model-field=\"true\"><option value=\"yes\" "+(service[key]==="yes"?"selected":"")+">Sí</option><option value=\"no\" "+(service[key]==="no"?"selected":"")+">No</option></select></label>";
  const editor="<form class=\"inline-editor\" data-editor-form=\"true\" hidden><h3>Editar ficha</h3><div class=\"edit-fields\">"+
    "<label>Nombre<input name=\"first_name\" value=\""+safeText(customer.first_name)+"\" required /></label>"+
    "<label>Apellidos<input name=\"last_name\" value=\""+safeText(customer.last_name)+"\" required /></label>"+
    "<label>Teléfono<input name=\"phone\" type=\"tel\" value=\""+safeText(customer.phone)+"\" required /></label>"+
    "<label>Correo electrónico<input name=\"email\" type=\"email\" value=\""+safeText(customer.email)+"\" required /></label>"+
    "<label>Número de cliente<input name=\"company_customer_number\" value=\""+safeText(customer.company_customer_number||"")+"\" /></label>"+
    "<label>Estado<select name=\"status\"><option value=\"active\" "+(customer.status==="active"?"selected":"")+">Activo</option><option value=\"churned\" "+(customer.status==="churned"?"selected":"")+">Dado de baja</option></select></label>"+
    "<label class=\"churn-date-field\" "+(customer.status==="churned"?"":"hidden")+">Fecha de baja<input name=\"churn_date\" type=\"date\" value=\""+safeText(customer.churn_date||"")+"\" "+(customer.status==="churned"?"required":"")+"></label>"+
    input("account_length","Antigüedad (meses)")+
    input("number_vmail_messages","Mensajes de buzón")+
    input("total_day_minutes","Minutos de día","number","0.1")+
    input("total_day_calls","Llamadas de día")+
    input("total_eve_minutes","Minutos de tarde","number","0.1")+
    input("total_eve_calls","Llamadas de tarde")+
    input("total_night_minutes","Minutos de noche","number","0.1")+
    input("total_night_calls","Llamadas de noche")+
    input("total_intl_minutes","Minutos internacionales","number","0.1")+
    input("total_intl_calls","Llamadas internacionales")+
    input("customer_service_calls","Llamadas a atención")+
    "<label>Estado (código EE. UU.)<input name=\"state\" data-model-field=\"true\" maxlength=\"10\" value=\""+safeText(service.state||"")+"\" required /></label>"+
    options("international_plan","Plan internacional")+options("voice_mail_plan","Plan de buzón de voz")+
    "</div><div class=\"preview-risk\" data-preview-risk=\"true\">"+safeText(risk)+"</div><div class=\"edit-actions\"><button type=\"submit\" class=\"btn btn-primary btn-small\">Guardar</button><button type=\"button\" class=\"btn btn-outline btn-small\" data-action=\"cancel-edit\">Cancelar</button></div></form>";
  return "<article class=\"customer-card\" data-customer-id=\""+customer.customer_id+"\"><div class=\"customer-card-head\"><div><strong>"+safeText(customer.first_name)+" "+safeText(customer.last_name)+"</strong><small>ID "+customer.customer_id+" · "+safeText(customer.company_customer_number||"sin número externo")+" · "+safeText(status)+"</small></div><span class=\"risk-tag "+(customer.risk_level||"pending")+"\">"+safeText(risk)+"</span></div><div class=\"contact-grid\"><span>Teléfono <strong>"+safeText(customer.phone)+"</strong></span><span>Correo <strong>"+safeText(customer.email)+"</strong></span><span>Último cálculo <strong>"+safeText(customer.prediction_at?new Date(customer.prediction_at).toLocaleString("es-ES"):"Sin cálculo vigente")+"</strong></span></div><div class=\"customer-actions\"><button class=\"btn btn-outline btn-small\" data-action=\"edit\">Modificar</button><button class=\"btn btn-outline btn-small danger-button\" data-action=\"delete\">Eliminar</button>"+(customer.status==="active"&&(customer.risk_stale||customer.risk_score===null||customer.risk_score===undefined)?"<button class=\"btn btn-primary btn-small\" data-action=\"recalculate\">Recalcular riesgo</button>":"")+"</div>"+editor+"</article>";
}
function bindCustomerActions(){
  document.querySelectorAll(".customer-card").forEach(card=>{
    const id=card.dataset.customerId;
    card.querySelectorAll("[data-action]").forEach(button=>button.addEventListener("click",async()=>{
      const action=button.dataset.action,form=card.querySelector("[data-editor-form]");
      if(action==="edit"){form.hidden=false;button.disabled=true;bindEditor(form,card,id);return;}
      if(action==="cancel-edit"){form.hidden=true;card.querySelector('[data-action="edit"]').disabled=false;return;}
      if(action==="delete"){
        const name=card.querySelector(".customer-card-head strong").textContent;
        if(!window.confirm("Vas a eliminar definitivamente a "+name+" y todo su historial. ¿Continuar?"))return;
        if(!window.confirm("Confirmación final: esta eliminación no se puede deshacer. ¿Eliminar la ficha?"))return;
        try{await requestJson("/api/customers/"+id,{method:"DELETE"});await refreshCustomerResults();}catch(e){displayError(e.message);}return;
      }
      if(action==="recalculate"){
        button.disabled=true;
        try{await requestJson("/api/customers/"+id+"/recalculate",{method:"POST"});await refreshCustomerResults();}catch(e){displayError(e.message);button.disabled=false;}
      }
    }));
  });
}
function editorPayload(form){
  const data=Object.fromEntries(new FormData(form).entries());
  for(const key of ["account_length","number_vmail_messages","total_day_calls","total_eve_calls","total_night_calls","total_intl_calls","customer_service_calls"])data[key]=Number.parseInt(data[key],10);
  for(const key of ["total_day_minutes","total_eve_minutes","total_night_minutes","total_intl_minutes"])data[key]=Number.parseFloat(data[key]);
  data.state=data.state.trim().toUpperCase();
  data.company_customer_number=data.company_customer_number.trim()||null;
  data.churn_date=data.status==="churned"?data.churn_date:null;
  return data;
}
function bindEditor(form,card,id){
  const date=form.querySelector(".churn-date-field"),risk=form.querySelector("[data-preview-risk]");
  let timer;
  const preview=async()=>{
    const payload=editorPayload(form);
    if(payload.status!=="active"){risk.textContent="Las bajas no tienen riesgo vigente.";return;}
    risk.textContent="Calculando vista previa…";
    try{const result=await requestJson("/api/customers/"+id+"/preview",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});risk.textContent=result.risk_score===null?result.message:"Vista previa: "+result.risk_score+"% · riesgo "+result.risk_level+" (aún sin guardar)";}catch(e){risk.textContent=e.message;}
  };
  form.querySelector('[name="status"]').addEventListener("change",event=>{
    const isChurned=event.target.value==="churned";date.hidden=!isChurned;date.querySelector("input").required=isChurned;
    if(isChurned)date.querySelector("input").value="";
    risk.textContent=isChurned?"Las bajas no tienen riesgo vigente.":"Al reactivar, pulsa «Recalcular riesgo» para obtener una nueva puntuación.";
  });
  form.querySelectorAll("[data-model-field]").forEach(input=>{
    const handler=()=>{clearTimeout(timer);timer=setTimeout(preview,350);};
    input.addEventListener("input",handler);input.addEventListener("change",handler);
  });
  form.addEventListener("submit",async event=>{
    event.preventDefault();if(!form.reportValidity())return;
    const save=form.querySelector('[type="submit"]');save.disabled=true;
    try{await requestJson("/api/customers/"+id,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(editorPayload(form))});await refreshCustomerResults();}catch(e){displayError(e.message);save.disabled=false;}
  });
}
function renderCustomerPagination(totalItems,page){
  const host=$("#customer-pagination");
  if(!host)return;
  if(totalItems<=PAGE_SIZE){host.hidden=true;host.innerHTML="";return;}
  const totalPages=Math.ceil(totalItems/PAGE_SIZE);
  const start=(page-1)*PAGE_SIZE+1;
  const end=Math.min(page*PAGE_SIZE,totalItems);
  host.hidden=false;
  host.innerHTML=`<button class="btn btn-outline btn-small" type="button" data-page-action="prev" ${page<=1?"disabled":""}>← Anterior</button><span class="pagination-info">Página ${page} de ${totalPages} (mostrando ${start}–${end} de ${totalItems})</span><button class="btn btn-outline btn-small" type="button" data-page-action="next" ${page>=totalPages?"disabled":""}>Siguiente →</button>`;
  host.querySelectorAll("[data-page-action]").forEach(button=>button.addEventListener("click",()=>{
    const nextPage=button.dataset.pageAction==="prev"?page-1:page+1;
    renderCustomerResults(lastCustomerResults,nextPage);
    $("#customer-browser").scrollIntoView({behavior:"smooth",block:"start"});
  }));
}
function sortCustomersByRisk(customers){
  return [...customers].sort((a,b)=>{
    const aMissing=a.risk_score===null||a.risk_score===undefined;
    const bMissing=b.risk_score===null||b.risk_score===undefined;
    if(aMissing!==bMissing)return aMissing?1:-1;
    if(!aMissing&&b.risk_score!==a.risk_score)return b.risk_score-a.risk_score;
    const last=(a.last_name||"").localeCompare(b.last_name||"","es",{sensitivity:"base"});
    if(last!==0)return last;
    return (a.first_name||"").localeCompare(b.first_name||"","es",{sensitivity:"base"});
  });
}
function renderCustomerResults(data,page=1){
  lastCustomerResults=data;
  const customers=sortCustomersByRisk(data.customers||[]);
  const totalPages=Math.max(1,Math.ceil(customers.length/PAGE_SIZE));
  currentCustomerPage=Math.min(Math.max(1,page),totalPages);
  const start=(currentCustomerPage-1)*PAGE_SIZE;
  const pageItems=customers.slice(start,start+PAGE_SIZE);
  renderCustomerStats(data);
  const list=$("#customer-list");
  list.innerHTML=pageItems.length?pageItems.map(customerCard).join(""):'<p class="empty-state">No se encontraron clientes.</p>';
  bindCustomerActions();
  renderCustomerPagination(customers.length,currentCustomerPage);
}
async function runGlobalSearch(){
  const field=$("#search-field").value,q=$("#customer-search").value.trim();
  if(!q)return;
  activeCustomerSearch={field,q};activeRiskFilter=null;currentCustomerPage=1;
  document.querySelectorAll(".risk-filter").forEach(button=>button.classList.remove("active"));
  try{renderCustomerResults(await requestJson("/api/customers/search?"+new URLSearchParams({field,q})),1);}catch(e){displayError(e.message);}
}
async function loadCustomers(riskLevel,analysisId=null,page=1){
  const normalizedAnalysisId=analysisId===undefined?null:analysisId;
  activeRiskFilter={riskLevel,analysisId:normalizedAnalysisId};activeCustomerSearch=null;
  $("#customer-browser").scrollIntoView({behavior:"smooth",block:"start"});
  try{
    const params=new URLSearchParams({risk_level:riskLevel});
    if(normalizedAnalysisId!==null)params.set("analysis_id",String(normalizedAnalysisId));
    const data=await requestJson("/api/customers?"+params);
    const customers=data.customers.map(c=>({...c,status:c.status||"active",risk_stale:Boolean(c.risk_stale)}));
    const counts=Object.fromEntries(["alto","medio","bajo"].map(key=>[key,customers.filter(c=>c.risk_level===key).length]));
    const total=customers.length;
    const risk_distribution=Object.fromEntries(["alto","medio","bajo"].map(key=>[key,{count:counts[key],percentage:total?Math.round(counts[key]/total*1000)/10:0}]));
    renderCustomerResults({total_count:total,active_count:total,churned_count:0,scored_active_count:total,active_without_score_count:0,average_score:total?Math.round(customers.reduce((sum,c)=>sum+c.risk_score,0)/total*10)/10:0,risk_distribution,customers},page);
  }catch(e){displayError(e.message);}
}
async function refreshCustomerResults(){
  const search=activeCustomerSearch?{...activeCustomerSearch}:null;
  const risk=activeRiskFilter?{...activeRiskFilter}:null;
  const page=currentCustomerPage;
  const currentSummary=getSummary();
  if(!currentSummary||currentSummary.analysis_id===null||currentSummary.analysis_id===undefined){
    showStats(await requestJson("/api/demo"));
  }
  if(search){renderCustomerResults(await requestJson("/api/customers/search?"+new URLSearchParams(search)),page);return;}
  if(risk){await loadCustomers(risk.riskLevel,risk.analysisId,page);return;}
  $("#customer-list").innerHTML='<p class="empty-state">Busca un cliente para ver su ficha y riesgo.</p>';
  renderCustomerPagination(0,1);
}
async function initStats() {
  const summary=getSummary();
  try{
    const data=summary||await requestJson("/api/demo");
    showStats(data);
    $("#customer-search-form").addEventListener("submit",event=>{event.preventDefault();runGlobalSearch();});
    $("#customer-search").addEventListener("input",()=>{activeCustomerSearch=null;});
    const globalButton=$("#view-global-button");
    if(globalButton){
      globalButton.addEventListener("click",async()=>{
        clearSummary();
        activeRiskFilter=null;
        activeCustomerSearch=null;
        lastCustomerResults=null;
        currentCustomerPage=1;
        $("#group-summary").innerHTML="";
        $("#customer-list").innerHTML='<p class="empty-state">Busca un cliente para ver su ficha y riesgo.</p>';
        renderCustomerPagination(0,1);
        try{showStats(await requestJson("/api/demo"));}
        catch(error){displayError(error.message);}
      });
    }
  }catch(error){$("#summary-grid").innerHTML='<div class="notice">No se han podido cargar los resultados.</div>';displayError(error.message);}
}
function initAnalysis() {
  const uploadButton = $("#upload-button");
  const fileInput = $("#file-input");
  const manualForm = $("#manual-form");
  const queue = [];
  uploadButton.addEventListener("click", async () => {
    const file = fileInput.files[0];
    if (!file) return displayError("Selecciona un archivo .xlsx o .csv.");
    const form = new FormData();
    form.append("file", file);
    uploadButton.disabled = true;
    uploadButton.textContent = "Analizando…";
    try {
      const result=await requestWithConfirmation("/api/analyze/file",{method:"POST",body:form},()=>{form.set("confirm_matches","true");return requestJson("/api/analyze/file",{method:"POST",body:form});});
      setSummary(result);
      window.location.href = "/estadisticas";
    } catch (error) { displayError(error.message); }
    finally { uploadButton.disabled = false; uploadButton.innerHTML = 'Analizar archivo <span>→</span>'; }
  });

  function readManualPayload() {
    const payload = Object.fromEntries(new FormData(manualForm).entries());
    for (const key of ["account_length","number_vmail_messages","total_day_calls","total_eve_calls","total_night_calls","total_intl_calls","customer_service_calls"]) payload[key] = Number.parseInt(payload[key],10);
    for (const key of ["total_day_minutes","total_eve_minutes","total_night_minutes","total_intl_minutes"]) payload[key] = Number.parseFloat(payload[key]);
    return payload;
  }
  $("#add-client").addEventListener("click", () => {
    if (!manualForm.reportValidity()) return;
    if (queue.length >= 500) return displayError("La lista manual está limitada a 500 clientes.");
    queue.push(readManualPayload());
    $("#queue-count").textContent = `${queue.length} cliente${queue.length === 1 ? "" : "s"} añadido${queue.length === 1 ? "" : "s"}`;
    $("#queue-preview").innerHTML = queue.map((client,index) => `<span class="queue-chip">Cliente ${index + 1} · ${client.state}</span>`).join("");
    $("#analyze-queue").hidden = false;
  });
  $("#analyze-queue").addEventListener("click", async () => {
    const button = $("#analyze-queue");
    button.disabled = true;
    button.textContent = "Analizando…";
    try {
      const result=await requestWithConfirmation("/api/analyze/manual-batch",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({clients:queue})},()=>requestJson("/api/analyze/manual-batch",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({clients:queue,confirm_matches:true})}));
      setSummary(result);
      window.location.href = "/estadisticas";
    } catch (error) { displayError(error.message); }
    finally { button.disabled = false; button.textContent = "Analizar lista"; }
  });

  manualForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = manualForm.querySelector('button[type="submit"]');
    const message = $("#form-message");
    button.disabled = true;
    button.textContent = "Calculando…";
    message.textContent = "";
    try {
      const payload=readManualPayload();
      const result=await requestWithConfirmation("/api/analyze/manual",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)},()=>requestJson("/api/analyze/manual",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...payload,confirm_matches:true})}));
      setSummary(result);
      window.location.href = "/estadisticas";
    } catch (error) { message.textContent = error.message; }
    finally { button.disabled = false; button.innerHTML = 'Calcular riesgo <span>→</span>'; }
  });
}
function initNavigation() {
  const toggle = $(".menu-toggle");
  const nav = $(".nav");
  toggle.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    toggle.setAttribute("aria-expanded", String(open));
  });
  nav.addEventListener("click", (event) => {
    if (event.target.closest("a")) nav.classList.remove("open");
  });
}

const pathname = window.location.pathname.replace(/\/$/,"") || "/";
const page = pathname === "/analisis" ? "analysis" : pathname === "/estadisticas" ? "stats" : "home";
const content = page === "analysis" ? analysisPage() : page === "stats" ? statsPage() : homePage();
$("#app").innerHTML = layout(content, page);
$("#app").dataset.rendered = "true";
initNavigation();
if (page === "analysis") initAnalysis();
if (page === "stats") initStats();
if (page === "home") initHome();
