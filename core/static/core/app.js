/* EduPath — fonctions communes du front-end : appels à l'API Django (communication FE ↔ BE) */

function cookie(nom) {
  const m = document.cookie.match('(^|;)\\s*' + nom + '\\s*=\\s*([^;]+)');
  return m ? decodeURIComponent(m.pop()) : '';
}

/** Appel de l'API back-end : renvoie le JSON ou lève une erreur lisible. */
async function api(url, methode = 'GET', donnees = null) {
  const options = { method: methode, headers: { 'X-CSRFToken': cookie('csrftoken') } };
  if (donnees) { options.headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(donnees); }
  const rep = await fetch(url, options);
  const json = await rep.json().catch(() => ({ erreur: 'Réponse invalide du serveur' }));
  if (!rep.ok) throw new Error(json.erreur || ('Erreur ' + rep.status));
  return json;
}

function toast(message, erreur = false) {
  const t = document.getElementById('toast');
  t.textContent = message; t.className = 'visible' + (erreur ? ' erreur' : '');
  clearTimeout(t._timer); t._timer = setTimeout(() => t.className = '', 3200);
}

function echapper(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/** Coloration syntaxique simple d'une requête SPARQL. */
function colorerSparql(q) {
  let h = echapper(q);
  h = h.replace(/(^|\s)(#[^\n]*)/gm, '$1<span class="com">$2</span>');
  h = h.replace(/(&quot;[^\n]*?&quot;)/g, '<span class="str">$1</span>');
  h = h.replace(/\b(PREFIX|SELECT|DISTINCT|WHERE|FILTER|OPTIONAL|NOT|EXISTS|INSERT|DELETE|DATA|ORDER BY|GROUP BY|AS|COUNT|BIND|COALESCE|VALUES|IN|ASK|GROUP_CONCAT|LCASE|CONTAINS|STR|STRAFTER|UNION|separator|a)\b/g,
                '<span class="kw">$1</span>');
  h = h.replace(/(\?[A-Za-z_]+)/g, '<span class="var">$1</span>');
  h = h.replace(/(edu:[A-Za-z_]+)/g, '<span class="uri">$1</span>');
  return h;
}

/** Affiche une ou plusieurs requêtes SPARQL dans un conteneur. */
function afficherSparql(conteneur, requetes, titre = 'Voir la requête SPARQL exécutée', ouvert = false) {
  const el = typeof conteneur === 'string' ? document.getElementById(conteneur) : conteneur;
  if (!el) return;
  const liste = Array.isArray(requetes) ? requetes : [requetes];
  el.innerHTML = `<details class="sparql" ${ouvert ? 'open' : ''}><summary>${titre} (${liste.length})</summary>` +
    liste.map(q => `<pre class="code">${colorerSparql(q)}</pre>`).join('') + '</details>';
}

/** Construit un tableau HTML à partir d'une liste d'objets. */
function tableau(colonnes, lignes, entetes = {}) {
  if (!lignes.length) return '<div class="vide">Aucun résultat</div>';
  return '<div class="table-wrap"><table><thead><tr>' +
    colonnes.map(c => `<th>${echapper(entetes[c] || c)}</th>`).join('') + '</tr></thead><tbody>' +
    lignes.map(l => '<tr>' + colonnes.map(c => `<td>${echapper(l[c] ?? '')}</td>`).join('') + '</tr>').join('') +
    '</tbody></table></div>';
}

function remplirSelect(id, items, vide = 'Tous') {
  const s = document.getElementById(id);
  if (!s) return;
  s.innerHTML = (vide !== null ? `<option value="">${vide}</option>` : '') +
    items.map(i => typeof i === 'string' ? `<option>${echapper(i)}</option>`
                                         : `<option value="${echapper(i.id)}">${echapper(i.label)}</option>`).join('');
}

function cases(id, items, nom, coches = []) {
  document.getElementById(id).innerHTML = items.map(i =>
    `<label><input type="checkbox" name="${nom}" value="${echapper(i.id)}" ${coches.includes(i.id) ? 'checked' : ''}>
     ${echapper(i.label.split(' — ')[0])}</label>`).join('');
}
const valeursCochees = nom => [...document.querySelectorAll(`input[name="${nom}"]:checked`)].map(x => x.value);

function ouvrir(id) { document.getElementById(id).classList.add('ouverte'); }
function fermer(id) { document.getElementById(id).classList.remove('ouverte'); }

const navToggle = document.getElementById('nav-toggle');
if (navToggle) {
  navToggle.addEventListener('click', () => {
    const ouverte = document.querySelector('.navbar').classList.toggle('ouverte');
    navToggle.setAttribute('aria-expanded', ouverte ? 'true' : 'false');
  });
}

/* Indicateur de la source de données (Fuseki ou graphe local) dans la barre supérieure */
api('/api/statut').then(s => {
  const el = document.getElementById('source');
  if (!el) return;
  el.title = s.endpoint || '';
  el.innerHTML = s.source === 'fuseki'
    ? `<span class="point ok"></span><b>Connecté à Fuseki</b>`
    : `<span class="point local"></span><b>Mode local (rdflib)</b>`;
}).catch(() => {});
