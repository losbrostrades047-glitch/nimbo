/* Idiomas en la pantalla. La misma lista de textos (idiomas.tsv) y de órdenes (ordenes.tsv) que usa el programa del PC. */
const Idiomas = (() => {
  const OTROS = ['en', 'fr', 'pt', 'de', 'it'];
  const LOCAL = { es: 'es-ES', en: 'en-GB', fr: 'fr-FR', pt: 'pt-PT', de: 'de-DE', it: 'it-IT' };
  const NOMBRES = { es: 'Español', en: 'English', fr: 'Français', pt: 'Português', de: 'Deutsch', it: 'Italiano' };
  const INGLES = { es: 'Spanish', en: 'British English', fr: 'French', pt: 'European Portuguese', de: 'German', it: 'Italian' };
  let idioma = 'es', exactos = new Map(), moldes = [], ordenes = [];

  /* ---- Fechas y horas ---- */
  const DIA_ES = 'lunes martes miércoles jueves viernes sábado domingo'.split(' ');
  const MES_ES = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split(' ');
  const SUELTAS = { 'hoy': ['today', 'aujourd\'hui', 'hoje', 'heute', 'oggi'], 'mañana': ['tomorrow', 'demain', 'amanhã', 'morgen', 'domani'],
    'pasado mañana': ['the day after tomorrow', 'après-demain', 'depois de amanhã', 'übermorgen', 'dopodomani'],
    'todos los días': ['every day', 'tous les jours', 'todos os dias', 'jeden Tag', 'ogni giorno'] };
  const A_LAS = { en: 'at', fr: 'à', pt: 'às', de: 'um', it: 'alle' }, DENTRO = { en: 'in', fr: 'dans', pt: 'daqui a', de: 'in', it: 'tra' };
  const Y = { en: 'and', fr: 'et', pt: 'e', de: 'und', it: 'e' }, MEDIA = { en: 'a half', fr: 'demie', pt: 'meia', de: 'eine halbe', it: 'mezza' };
  const UNIDADES = { segundo: ['second seconds', 'seconde secondes', 'segundo segundos', 'Sekunde Sekunden', 'secondo secondi'],
    minuto: ['minute minutes', 'minute minutes', 'minuto minutos', 'Minute Minuten', 'minuto minuti'],
    hora: ['hour hours', 'heure heures', 'hora horas', 'Stunde Stunden', 'ora ore'], 'día': ['day days', 'jour jours', 'dia dias', 'Tag Tage', 'giorno giorni'] };
  const NUMEROS = 'cero una dos tres cuatro cinco seis siete ocho nueve diez once doce'.split(' ');
  const nombre = (que, n) => new Intl.DateTimeFormat(LOCAL[idioma], { [que]: 'long', timeZone: 'UTC' }).format(que === 'weekday' ? Date.UTC(2024, 0, 1 + n) : Date.UTC(2024, n, 1));
  const num = x => x === 'un' || x === 'una' ? 1 : NUMEROS.includes(x) ? NUMEROS.indexOf(x) : +x;
  const HORA = new RegExp('^(a las |a la |las |la )?(\\d{1,2}|' + NUMEROS.join('|') + ')(?::(\\d\\d))?(?: (y|menos) (media|cuarto|\\d{1,2}))?( en punto)?(?: de la (mañana|tarde|noche|madrugada))?$');
  const DURA = /^(\d+|una?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez) (segundo|minuto|hora|día)s?(?: y (?:(media)|(\d+|una?) (segundo|minuto)s?))?$/;
  const unidad = (n, u) => n + ' ' + UNIDADES[u][OTROS.indexOf(idioma)].split(' ')[n === 1 ? 0 : 1];

  function duracion(s) {
    const m = DURA.exec(s);
    return m && unidad(num(m[1]), m[2]) + (m[3] ? ` ${Y[idioma]} ${MEDIA[idioma]}` : m[4] ? ` ${Y[idioma]} ${unidad(num(m[4]), m[5])}` : '');
  }
  function dia(s) {
    if (SUELTAS[s]) return SUELTAS[s][OTROS.indexOf(idioma)];
    const m = new RegExp(`^(?:el |los )?(${DIA_ES.join('|')})s?(?:,? (?:día )?(\\d{1,2})(?: de (${MES_ES.join('|')})(?: de (\\d{4}))?)?)?$`).exec(s);
    if (!m) return null;
    const d = nombre('weekday', DIA_ES.indexOf(m[1]));
    if (!m[2]) return idioma === 'en' ? 'on ' + d : d;
    const mes = m[3] ? ' ' + nombre('month', MES_ES.indexOf(m[3])) : '', ano = m[4] ? ' ' + m[4] : '';
    if (idioma === 'pt') return `${d}, ${m[2]}${mes && ' de' + mes}${ano && ' de' + ano}`;
    return idioma === 'de' ? `${d}, ${m[2]}.${mes}${ano}` : `${d} ${m[2]}${mes}${ano}`;
  }
  function momento(s) {
    let d = s.startsWith('en ') && duracion(s.slice(3));
    if (d) return DENTRO[idioma] + ' ' + d;
    if ((d = dia(s))) return d;
    let m = HORA.exec(s), corte;
    d = '';
    if (!m && (corte = s.search(/ a las? /)) > 0 && (d = dia(s.slice(0, corte)))) m = HORA.exec(s.slice(corte + 1));
    if (!m || !(m[1] || m[3] || m[4] || m[6] || m[7])) return null;
    let h = num(m[2]), mi = +(m[3] || 0);
    if (m[5]) {
      mi = m[5] === 'media' ? 30 : m[5] === 'cuarto' ? 15 : +m[5];
      if (m[4] === 'menos') { h = (h + 23) % 24; mi = 60 - mi; }
    }
    if ((m[7] === 'tarde' || m[7] === 'noche') && h < 12) h += 12;
    else if ((m[7] === 'madrugada' || m[7] === 'noche') && h === 12) h = 0;
    const mm = String(mi).padStart(2, '0');
    const hora = idioma === 'en' && (m[7] || h > 12) ? `${h % 12 || 12}${mi ? ':' + mm : ''} ${h < 12 ? 'am' : 'pm'}` : `${h}:${mm}`;
    return [d, (m[1] || '').startsWith('a') && A_LAS[idioma], hora].filter(Boolean).join(' ');
  }

  /* ---- Del español al idioma elegido ---- */
  const escapar = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  function rellenar(salida, trozos) {
    if (salida.includes('{{')) return salida.replace(/\{\{(\d)\}\}/g, (_, n) => trozos[n - 1]);
    let k = 0;
    return salida.replace(/\{\}/g, () => trozos[k++]);
  }
  function frase(s, minimo, hondo = 0) {
    if (exactos.has(s)) return exactos.get(s);
    const t = momento(s) || duracion(s);
    if (t) return t;
    if (hondo > 3 || /^[\d.,:\s°%+-]*$/.test(s)) return s;
    for (const m of moldes) {
      if (m.letras < minimo) break;
      const g = m.patron.exec(s);
      if (!g) continue;
      const trozos = g.slice(1).map(x => frase(x, minimo, hondo + 1));
      if (m.enlace && (!hondo || trozos.some((x, i) => x === g[i + 1]))) continue;
      return rellenar(m.salida, trozos);
    }
    const coma = s.lastIndexOf(', '), punto = s.endsWith('.') ? '.' : '';
    const cuando = coma > 0 && momento(s.slice(coma + 2, punto ? -1 : undefined));
    return cuando ? `${frase(s.slice(0, coma), minimo, hondo + 1)}, ${cuando}${punto}` : s;
  }
  // Un rótulo de la pantalla: entero, conservando los espacios de los lados
  function rotulo(texto) {
    if (idioma === 'es' || !/\p{L}/u.test(texto)) return texto;
    const s = texto.replace(/\s+/g, ' ').trim(), t = frase(s, 6);
    return t === s ? texto : texto.match(/^\s*/)[0] + t + texto.match(/\s*$/)[0];
  }
  // Una respuesta hablada: frase a frase
  function tr(texto) {
    if (idioma === 'es' || !texto) return texto;
    const s = String(texto).replace(/\s+/g, ' ').trim();
    if (exactos.has(s)) return exactos.get(s);
    return s.replace(/(\d) coma (\d)/g, idioma === 'en' ? '$1.$2' : '$1,$2').split(/(?<=[.?!])\s+/).map(p => {
      const t = frase(p, 0);
      return t === p ? p : t[0].toUpperCase() + t.slice(1);
    }).join(' ').replace(' for on ', ' for ');
  }

  /* ---- La página entera ---- */
  const CAMPOS = ['placeholder', 'title', 'aria-label'];
  function traducir(nodo) {
    if (nodo.nodeType === 3) {
      const p = nodo.parentElement;
      if (!p || p.closest('script,style,[data-sin-traducir]')) return;
      const t = rotulo(nodo.data);
      if (t !== nodo.data) nodo.data = t;
    } else if (nodo.nodeType === 1 && !nodo.closest('script,style')) {
      if (!nodo.closest('[data-sin-traducir]')) for (const c of CAMPOS) {
        const v = nodo.getAttribute(c), t = v && rotulo(v);
        if (t !== v) nodo.setAttribute(c, t);
      }
      for (const h of [...nodo.childNodes]) traducir(h);
    }
  }
  function vigilar(documento) {
    if (idioma === 'es') return;
    documento.documentElement.lang = idioma;
    documento.title = rotulo(documento.title);
    traducir(documento.body);
    new MutationObserver(cambios => {
      for (const c of cambios) {
        if (c.type === 'childList') c.addedNodes.forEach(traducir);
        else traducir(c.target);
      }
    }).observe(documento.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: CAMPOS });
  }

  /* ---- Del inglés a la orden en español ---- */
  const CIFRAS = {};
  'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split(' ').forEach((w, i) => { CIFRAS[w] = i; });
  Object.assign(CIFRAS, { thirty: 30, forty: 40, fifty: 50, sixty: 60, ninety: 90 });
  const C = Object.keys(CIFRAS).join('|');
  const NUMERO = new RegExp(`\\b(${C})\\b(?= (?:second|minute|hour|day|am\\b|pm\\b|o ?clock|percent|plus|minus|times|divided|and a half)|$)|(?<=\\bat )(${C})\\b`, 'g');
  const D = '(?:half an hour|(?:an?|\\d+) (?:second|minute|hour)s?(?: and (?:a half|\\d+ (?:second|minute)s?))?|an hour and a half)';
  const DIA = 'every day|tomorrow|today|tonight|(?:on |next )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)';
  const T = `(?:in ${D}|(?:(?:${DIA}) )?(?:at|for|by) \\d{1,2}(?::\\d\\d)?(?: ?[ap]m| o ?clock)?(?: in the (?:morning|afternoon|evening)| at night)?(?: (?:${DIA}))?|(?:${DIA}) \\d{1,2}(?::\\d\\d)? ?[ap]m)`;
  const DIA_EN = 'monday tuesday wednesday thursday friday saturday sunday'.split(' ');
  function duraEs(s) {
    if (s === 'half an hour') return 'media hora';
    const m = /^(an?|\d+) (second|minute|hour)s?(?: and (?:(a half)|(\d+) (second|minute)s?))?$/.exec(s), u = { second: 'segundo', minute: 'minuto', hour: 'hora' };
    const pon = (n, x) => n === 'a' || n === 'an' || n === '1' ? (x === 'hour' ? 'una ' : 'un ') + u[x] : `${n} ${u[x]}s`;
    return pon(m[1], m[2]) + (m[3] ? ' y media' : m[4] ? ' y ' + pon(m[4], m[5]) : '');
  }
  function cuandoEs(s) {
    if (s.startsWith('in ')) return 'en ' + duraEs(s.slice(3));
    const m = /(\d{1,2})(?::(\d\d))?(?: ?([ap])m)?/.exec(s);
    const ap = m[3] || (s.includes('in the morning') ? 'a' : /afternoon|evening|night/.test(s) ? 'p' : '');
    const h = ap ? m[1] % 12 + (ap === 'p' ? 12 : 0) : +m[1], n = DIA_EN.findIndex(d => s.includes(d));
    const d = s.includes('every day') ? 'todos los días ' : s.includes('tomorrow') ? 'mañana ' : n >= 0 ? `el ${DIA_ES[n]} ` : '';
    return `${d}a las ${h}${m[2] ? ':' + m[2] : ''}${ap === 'a' && h < 12 ? ' de la mañana' : ''}`;
  }
  function cuenta(s) {
    let t = s.replace(/^(?:whats|what is|calculate|how much is) /, '').replace(/(\d+(?:\.\d+)?) ?(?:%|percent) of/g, '$1 por ciento de').replace(/multiplied by|times| x /g, ' por ').replace(/divided by|over/g, ' entre ')
      .replace(/plus/g, ' mas ').replace(/minus/g, ' menos ').replace(/(?:the )?square root of/g, 'raiz cuadrada de').replace(/squared/g, ' al cuadrado').replace(/cubed/g, ' al cubo').replace(/to the power of/g, ' elevado a ')
      .replace(/\s+/g, ' ').trim();
    const sobra = t.replace(/por ciento de|por|entre|mas|menos|raiz cuadrada de|al cuadrado|al cubo|elevado a|[\d.,+*/()\s-]/g, '');
    return /\d/.test(t) && /[a-z+*/-]/.test(t) && !sobra ? 'cuánto es ' + t.replace(/(\d)\.(\d)/g, '$1,$2') : null;
  }
  function aEspanol(texto) {
    if (idioma !== 'en') return null;
    let s = texto.toLowerCase().replace(/['’]/g, '').replace(/\b([ap])\.\s?m\b\.?/g, '$1m').replace(/[?!,;"“”]|\.(?!\d)/g, ' ').replace(/\b(?:nimbo|please)\b/g, ' ').replace(/\s+/g, ' ').trim()
      .replace(/^(?:(?:hey|ok|okay|can you|could you|would you|will you|i want you to|i need you to|id like you to) )+(?=\w)/, '').replace(/\bwhat is\b/g, 'whats').replace(/\bhow is\b/g, 'hows')
      .replace(NUMERO, (_, a, b) => CIFRAS[a || b]);
    for (const [patron, salida, libres] of ordenes) {
      const m = patron.exec(s);
      if (!m) continue;
      const g = m.groups || {};
      return salida.replace('{t}', g.t ? cuandoEs(g.t) : '').replace('{d}', g.d ? duraEs(g.d) : '').replace(/\{(\d)\}/g, (_, n) => m[libres[n - 1]] || '');
    }
    return cuenta(s);
  }

  /* textos: [[español, traducción]…]; mandatos: [[inglés, español]…] */
  function poner(i, textos, mandatos) {
    idioma = LOCAL[i] ? i : 'es';
    exactos = new Map(); moldes = [];
    if (idioma === 'es') return;
    for (const [es, t] of textos || []) {
      if (!es.includes('{}')) exactos.set(es, t);
      else moldes.push({ letras: es === '{} y {}' ? 99 : es.replace(/\{\}/g, '').length, patron: new RegExp('^' + es.split('{}').map(escapar).join('(.+?)') + '$', 's'), salida: t, enlace: es === '{} y {}' });
    }
    moldes.sort((a, b) => b.letras - a.letras);
    ordenes = (mandatos || []).map(([p, s]) => {
      const fuente = p.replace('{t}', `(?<t>${T})`).replace('{d}', `(?<d>${D})`), libres = [];
      let n = 0;
      fuente.replace(/\\.|\((?!\?)|\(\?<[td]>/g, x => { if (x[0] === '(') { n++; if (x === '(') libres.push(n); } });
      return [new RegExp(`^(?:${fuente})$`), s, libres];
    });
  }
  return { poner, tr, rotulo, vigilar, aEspanol, LOCAL, NOMBRES, INGLES, get idioma() { return idioma; }, get local() { return LOCAL[idioma]; } };
})();
if (typeof module !== 'undefined') module.exports = Idiomas;
