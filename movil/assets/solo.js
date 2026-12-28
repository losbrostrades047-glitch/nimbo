  /* ---------- Nimbo sin PC: lo que contesta el propio móvil ---------- */
  const leer = (k, x) => { try { return JSON.parse(localStorage.getItem(k)) ?? x; } catch (e) { return x; } };
  const listas = { ver: () => leer('listas', {}), poner(l) { localStorage.setItem('listas', JSON.stringify(l)); } };
  const DIAS = ['domingo', 'lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado'];
  const web = async url => (await movil('web', { url })).texto;
  const hm = d => d.getHours() + ':' + String(d.getMinutes()).padStart(2, '0');

  // Palabras originales y su versión sin acentos, en paralelo: se busca en una y se responde con la otra
  function palabras(frase) {
    const W = frase.replace(/(\d)\.(\d\d)\b/g, '$1:$2').split(/\s+/).filter(w => plano(w) && !/^nimbo$/.test(plano(w)));
    return { W, p: W.map(w => plano(w).replace(/ /g, '')).join(' ') };
  }
  const NUM = '\\d{1,3}|una?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|quince|veinte|treinta|cuarenta';
  const DIA = 'todos los dias|cada dia|pasado manana|manana|hoy|(?:el )?(?:' + DIAS.join('|') + ')';
  const TIEMPO = new RegExp(`\\b(?:(?:en|dentro de) (?:(media) hora|(${NUM}) (segundo|minuto|hora)s?( y media)?)|(?:(${DIA}) )?a las? ((?:${NUM})(?::\\d\\d)?)(?: (y|menos) (media|cuarto|cinco|diez|veinte|veinticinco|\\d\\d?))?(?: (?:de|por) la (manana|tarde|noche|madrugada))?(?: en punto)?(?: (${DIA}))?)(?= |$)`);
  function momento(frase, ahora = new Date(), alarma = false) {
    const { W, p } = palabras(frase), m = p.match(TIEMPO);
    if (!m) return null;
    const a = p.slice(0, m.index).split(' ').filter(Boolean).length, b = m[0].trim().split(' ').length;
    const resto = [...W.slice(0, a), ...W.slice(a + b)].join(' ');
    if (m[1] || m[2]) {
      const n = m[1] ? 0.5 : numero(m[2]) + (m[4] ? 0.5 : 0);
      return n > 0 ? { cuando: +ahora + n * { segundo: 1e3, minuto: 6e4, hora: 36e5 }[m[3] || 'hora'], diario: false, resto } : null;
    }
    let [h, n = 0] = m[6].split(':').map(x => numero(x));
    const dia = m[5] || m[10] || '';
    if (m[7]) { const x = { media: 30, cuarto: 15, veinticinco: 25 }[m[8]] ?? numero(m[8]); if (m[7] === 'y') n = x; else { n = 60 - x; h = (h + 23) % 24; } }
    if (h > 23 || n > 59 || h < 0) return null;
    if (/tarde|noche/.test(m[9]) && h < 12) h += 12;
    else if (m[9] === 'noche' && h === 12) h = 0;
    const d = new Date(ahora);
    d.setHours(h, n, 0, 0);
    const suelto = !m[9] && !(alarma && h > 4) && h < 12 && (!dia || dia === 'hoy');
    if (dia.includes('pasado')) d.setDate(d.getDate() + 2);
    else if (dia === 'manana') d.setDate(d.getDate() + 1);
    else if (DIAS.some(x => dia.endsWith(x)) && !/dia/.test(dia)) { const q = (DIAS.findIndex(x => dia.endsWith(x)) - d.getDay() + 7) % 7; d.setDate(d.getDate() + (q || (d <= ahora ? 7 : 0))); }
    else if (d <= ahora) { if (suelto && +d + 432e5 > +ahora) d.setTime(+d + 432e5); else d.setDate(d.getDate() + 1); }
    return { cuando: +d, diario: /dias|cada/.test(dia), resto };
  }
  function cuandoEs(ms) {
    const d = new Date(ms), h = new Date(), q = Math.round((new Date(ms).setHours(0, 0, 0, 0) - h.setHours(0, 0, 0, 0)) / 864e5);
    return (q === 0 ? 'hoy' : q === 1 ? 'mañana' : 'el ' + d.toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric' })) + (d.getHours() === 1 ? ' a la ' : ' a las ') + hm(d);
  }

  function calcular(frase) {
    let t = frase.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/^.*?(?:cuanto (?:es|son|da)|calcula(?:me)?)\s+/, '').replace(/[¿?=]/g, '').trim();
    t = t.replace(/(\d)[.](\d{3})(?!\d)/g, '$1$2').replace(/(\d),(\d)/g, '$1.$2').replace(/(?:el )?([\d.]+) ?(?:%|por ciento) de(?:l)? /g, '$1/100*').replace(/(?:la )?raiz cuadrada de ([\d.]+)/g, '($1^0.5)')
      .replace(/ al cuadrado/g, '^2').replace(/ al cubo/g, '^3').replace(/ elevado a /g, '^').replace(/ (?:multiplicado )?por | x |×/g, '*').replace(/ (?:dividido )?(?:entre|por) |÷/g, '/').replace(/ mas /g, '+').replace(/ menos /g, '-').replace(/\s/g, '');
    if (!/^[\d.+\-*/^()]+$/.test(t) || !/\d[+\-*/^]/.test(t)) return null;
    let i = 0;
    const suma = () => { let v = producto(); while (t[i] === '+' || t[i] === '-') v = t[i++] === '+' ? v + producto() : v - producto(); return v; };
    const producto = () => { let v = potencia(); while (t[i] === '*' || t[i] === '/') v = t[i++] === '*' ? v * potencia() : v / potencia(); return v; };
    const potencia = () => { const b = unidad(); return t[i] === '^' ? (i++, b ** potencia()) : b; };
    const unidad = () => {
      if (t[i] === '-') { i++; return -unidad(); }
      if (t[i] === '(') { i++; const v = suma(); return t[i++] === ')' ? v : NaN; }
      const m = t.slice(i).match(/^\d+(?:\.\d+)?/);
      if (!m) return NaN;
      i += m[0].length;
      return +m[0];
    };
    const v = suma();
    return i < t.length || Number.isNaN(v) ? null : !Number.isFinite(v) ? 'Entre cero no se puede dividir.' : `Son ${v.toLocaleString(LOCAL, { maximumFractionDigits: 4, useGrouping: false })}.`;
  }

  const cielo = c => c === 0 ? 'despejado' : c <= 2 ? 'algunas nubes' : c === 3 ? 'nublado' : c <= 48 ? 'niebla' : c <= 57 ? 'llovizna' : c <= 67 || c >= 80 && c <= 82 ? 'lluvia' : c <= 86 && c !== 95 ? 'nieve' : 'tormenta';
  async function lugar(nombre) {
    const r = JSON.parse(await web('https://geocoding-api.open-meteo.com/v1/search?count=20&language=' + lengua + '&name=' + encodeURIComponent(nombre))).results || [];
    if (!r.length) throw new Error(`No encuentro ${nombre}.`);
    const v = x => (lengua === 'es' && x.country_code === 'ES' && x.population > 15000 ? 1e9 : 0) + (x.population || 0), m = r.reduce((a, b) => v(b) > v(a) ? b : a);
    return { nombre: m.name, lat: m.latitude, lon: m.longitude };
  }
  async function meteo(ciudad) {
    if (!ciudad && !gusto.ciudad) return null;
    let l = gusto.lugar;
    if (ciudad || !l || l.pedido !== gusto.ciudad) {
      l = { ...await lugar(ciudad || gusto.ciudad), pedido: ciudad || gusto.ciudad };
      if (!gusto.ciudad) gusto.ciudad = l.pedido = l.nombre;
      if (l.pedido === gusto.ciudad) { gusto.lugar = l; guardar(); }
    }
    const r = JSON.parse(await web(`https://api.open-meteo.com/v1/forecast?latitude=${l.lat.toFixed(2)}&longitude=${l.lon.toFixed(2)}&current=temperature_2m,weather_code&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto&forecast_days=7`));
    return { ciudad: l.nombre, ahora: Math.round(r.current.temperature_2m), cielo_ahora: cielo(r.current.weather_code), dias: r.daily.time.map((x, i) => ({ dia: x, cielo: cielo(r.daily.weather_code[i]), max: Math.round(r.daily.temperature_2m_max[i]), min: Math.round(r.daily.temperature_2m_min[i]), lluvia: r.daily.precipitation_probability_max[i] })) };
  }

  const EDICION = (([hl, gl]) => `hl=${hl}&gl=${gl}&ceid=${gl}:${hl.slice(0, 2)}`)({ es: ['es', 'ES'], en: ['en-GB', 'GB'], fr: ['fr', 'FR'], pt: ['pt-PT', 'PT'], de: ['de', 'DE'], it: ['it', 'IT'] }[lengua]);
  const LISTA = /(?:en|a|de) (?:la |mi )?(?:lista (?:de )?(?:la )?)?(compra|tareas|pendientes|deberes|ideas)$/;
  const AL_PC = /\b(correos?|gmail|subs|suscriptores|mi canal|mis? videos?|spotify|la pantalla|el pc|ordenador|volumen|siguiente cancion)\b/;
  const uno = l => l[Math.floor(Math.random() * l.length)];

  // Devuelve una función que responde, o null si eso toca a la IA
  function sinPC(frase) {
    const { W, p } = palabras(frase), ahora = new Date();
    let m, x;
    if (/^(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|que tal|como estas)( que tal| como estas)?$/.test(p)) return () => uno(['Hola. ¿En qué le ayudo?', 'A su servicio.', 'Aquí estoy. Usted dirá.']);
    if (/^(muchas )?gracias|^genial$|^perfecto$/.test(p)) return () => uno(['A usted.', 'Para eso estoy.', 'Un placer.']);
    if (/^(quien eres|como te llamas|que eres)$/.test(p)) return () => 'Soy Nimbo, su asistente. Ahora mismo le contesto desde el móvil.';
    if (/^(ayuda|que (puedes|sabes) hacer)$/.test(p)) return () => 'Puedo llamar, escribir mensajes, poner alarmas y recordatorios, llevar sus listas, decirle el tiempo y las noticias, hacer cuentas y usar la linterna o los mapas.' + (P.proveedor() ? ' Y hablar de lo que quiera.' : ' Con una clave de IA, además, hablo de lo que quiera: se pone en Ajustes.');
    if (/\bque hora es\b|^la hora$|\bdime la hora\b/.test(p)) return () => `${ahora.getHours() % 12 === 1 ? 'Es la' : 'Son las'} ${hm(ahora)}.`;
    if (/\bque (dia|fecha) es\b|^que dia es hoy$/.test(p)) return () => `Hoy es ${ahora.toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long' })}.`;
    if (/\bcara o cruz\b/.test(p)) return () => uno(['Cara.', 'Cruz.']);
    if (/\b(tira|lanza) (un|el) dado\b/.test(p)) return () => `Ha salido un ${1 + Math.floor(Math.random() * 6)}.`;
    if ((m = p.match(/\bnumero (?:al azar )?(?:del|entre) (\d+) (?:al|y) (\d+)/)) && +m[2] > +m[1]) return () => `El ${+m[1] + Math.floor(Math.random() * (+m[2] - +m[1] + 1))}.`;

    if (/^pon(me)? (una |la )?alarma|^despiertame|^alarma/.test(p) && (x = momento(frase, ahora, true))) return async () => {
      const d = new Date(x.cuando);
      if (x.diario || x.cuando - ahora > 864e5) { await movil('recordar', { cuando: x.cuando, texto: 'Alarma', llamar: true, diario: x.diario }); return `Le llamaré ${x.diario ? 'todos los días a las ' + hm(d) : cuandoEs(x.cuando)}.`; }
      await movil('alarma', { hora: d.getHours(), minuto: d.getMinutes() });
      return `Alarma puesta a las ${hm(d)}, en el reloj del móvil.`;
    };
    if (/\btemporizador\b|\bcuenta atras\b/.test(p) && (m = p.match(new RegExp(`(${NUM}) (segundo|minuto|hora)s?`)))) return async () => { await movil('temporizador', { segundos: numero(m[1]) * { segundo: 1, minuto: 60, hora: 3600 }[m[2]] }); return `Temporizador de ${m[1]} ${m[2]}${numero(m[1]) > 1 ? 's' : ''} en marcha.`; };
    const llamame = /^(?:me puedes llamar|puedes llamarme|quiero que me llames|llamame|hazme una llamada)\b/.test(p);
    if (llamame && !momento(frase)) return () => { setTimeout(() => llamar(), 400); return 'Aquí me tiene.'; };
    if (llamame || /^(?:recuerdame|avisame|recuerda|recordatorio|pon(?:me)? un recordatorio)\b/.test(p)) {
      x = momento(frase);
      if (!x) return () => 'Dígame también cuándo: por ejemplo, «recuérdame sacar la pizza en 10 minutos».';
      const texto = x.resto.replace(/^(?:me puedes llamar|puedes llamarme|quiero que me llames|ll[aá]mame|hazme una llamada|recu[eé]rdame|av[ií]same|recuerda|recordatorio|pon(?:me)? un recordatorio)[,:]?\s*/i, '').replace(/^(?:al (?:m[oó]vil|tel[eé]fono)\s*)?(?:(?:para|de|que|y)\s+)*/i, '').trim();
      return async () => {
        await movil('recordar', { cuando: Math.round(x.cuando), texto: texto || (llamame ? 'La llamada que me pidió' : 'Recordatorio'), llamar: llamame, diario: x.diario });
        return `${llamame ? 'Le llamaré' : 'Se lo recordaré'} ${x.diario ? 'todos los días a las ' + hm(new Date(x.cuando)) : cuandoEs(x.cuando)}.`;
      };
    }
    if (/\b(que|cuales) (recordatorios|alarmas) tengo\b|^mis (recordatorios|alarmas)$/.test(p)) return async () => {
      const { lista } = await movil('recordatorios');
      return lista.length ? lista.sort((a, b) => a.cuando - b.cuando).slice(0, 5).map(r => `${r.texto}, ${cuandoEs(r.cuando)}.`).join(' ') : 'No tiene recordatorios en el móvil.';
    };

    if ((m = p.match(/^(?:apunta(?:me)?|anade(?:me)?|agrega|mete|pon) (.+)$/)) && (/^(apunta|anade|agrega)/.test(p) || LISTA.test(p))) {
      const l = p.match(LISTA), nombre = l ? l[1] === 'pendientes' ? 'tareas' : l[1] : 'tareas', fin = l ? l[0].split(' ').length : 0, cosa = W.slice(1, W.length - fin).join(' ').replace(/[.,]$/, '');
      if (cosa) return () => { const L = listas.ver(); L[nombre] = [...(L[nombre] || []), cosa[0].toUpperCase() + cosa.slice(1)].slice(0, 100); listas.poner(L); return `Apuntado en ${nombre}.`; };
    }
    if ((m = p.match(/^(?:quita|borra|tacha) (?:el |la |los |las )?(.+?) (?:de|en) (?:la |mi )?(?:lista (?:de )?(?:la )?)?(compra|tareas|deberes|ideas)$/))) return () => {
      const L = listas.ver(), i = (L[m[2]] || []).findIndex(c => plano(c).includes(m[1]));
      if (i < 0) return `No veo eso en ${m[2]}.`;
      const [c] = L[m[2]].splice(i, 1);
      listas.poner(L);
      return `Quitado: ${c}.`;
    };
    if ((m = p.match(/\blista (?:de )?(?:la )?(compra|tareas|deberes|ideas)\b/)) || (m = p.match(/^que (?:tengo|hay) (?:en|de) (?:la )?(compra|tareas|deberes)$/))) return () => { const c = listas.ver()[m[1]] || []; return c.length ? `En ${m[1]}: ${c.join(', ')}.` : `No hay nada en ${m[1]}.`; };

    if (/\b(que tiempo|el tiempo|temperatura|va a llover|llueve|llovera|hace (frio|calor))\b/.test(p) && !/tiempo (que|para|tarda)/.test(p)) return async () => {
      const { W: V, p: q } = palabras(frase), c = q.match(/ en (.+?)(?: (?:hoy|manana|pasado manana))?$/);
      const t = await meteo(c ? V.slice(q.slice(0, c.index + 4).split(' ').length - 1).slice(0, c[1].split(' ').length).join(' ').replace(/[?.,!]/g, '') : '');
      if (!t) return 'Dígame su ciudad una vez, por ejemplo «qué tiempo hace en Madrid», y la recordaré.';
      const i = /pasado manana/.test(p) ? 2 : /manana/.test(p) ? 1 : 0, d = t.dias[i];
      const lluvia = d.lluvia >= 20 ? ` Hay un ${d.lluvia} % de probabilidad de lluvia.` : /lluvia|llovizna|tormenta/.test(d.cielo) ? '' : ' No se espera lluvia.';
      return i ? `${i === 1 ? 'Mañana' : 'Pasado mañana'} en ${t.ciudad}, ${d.cielo}, entre ${d.min} y ${d.max} grados.${lluvia}` : `En ${t.ciudad} hay ${t.ahora} grados y ${t.cielo_ahora}. Máxima de ${d.max}.${lluvia}`;
    };
    if (/\b(noticias|titulares|que ha pasado hoy)\b/.test(p)) return async () => {
      m = p.match(/(?:noticias|titulares) (?:de|del|sobre) (.+)$/);
      const x = new DOMParser().parseFromString(await web(m ? 'https://news.google.com/rss/search?' + EDICION + '&q=' + encodeURIComponent(m[1] + ' when:2d') : 'https://news.google.com/rss?' + EDICION), 'text/xml');
      const filas = [...x.querySelectorAll('item')].slice(0, 6).map(i => { const [, t, f] = (i.querySelector('title')?.textContent || '').match(/^(.*?)(?: - ([^-]+))?$/) || []; return { titulo: t, detalle: f, url: i.querySelector('link')?.textContent || '' }; }).filter(f => f.titulo);
      if (!filas.length) return 'No encuentro noticias ahora mismo.';
      tarjeta({ titulo: 'Noticias', filas });
      return 'Lo más destacado: ' + filas.slice(0, 3).map(f => f.titulo.replace(/[.]$/, '')).join('. ') + '.';
    };
    const cuenta = calcular(frase);
    if (cuenta) return () => cuenta;
    if (AL_PC.test(p)) return () => P.emparejado() ? 'Para eso necesito su PC, y ahora no llego a él. Mire que esté encendido.' : 'Eso lo hago a través de su PC. Puede conectarlo en Ajustes.';
    if (!P.proveedor() && (m = p.match(/^(?:quien (?:es|fue|era)|que (?:es|son|fue)|hablame de|busca) (?:el |la |los |las |un |una )?(.{2,60})$/))) return () => enciclopedia(m[1]);
    return null;
  }
  async function enciclopedia(tema) {
    const r = JSON.parse(await web(`https://${lengua}.wikipedia.org/w/api.php?action=query&generator=search&gsrlimit=1&prop=extracts&exintro=1&explaintext=1&exsentences=2&format=json&gsrsearch=` + encodeURIComponent(tema)));
    const e = Object.values(r.query?.pages || {})[0]?.extract;
    const f = e && e.replace(/\s*[([][^)\]]*[)\]]/g, '').replace(/\s+/g, ' ').trim().match(/.{30,}?[.](?=\s+\p{Lu}|$)/gu);
    return e ? (f ? f[0] + (f[1] && (f[0] + f[1]).length < 380 ? f[1] : '') : e.slice(0, 300)) : 'No encuentro nada sobre eso.';
  }
  // «who is…», «qu'est-ce que…»: sin clave de IA, lo cuenta la Wikipedia de cada idioma
  const QUIEN = /^(?:who|what|qui|quem|o que|wer|was|chi|cosa|che cosa) (?:is|are|was|were|est|était|é|foi|ist|war|sind|è|era|sono) (?:the |an? |le |la |les |un |une |o |um |uma |der |die |das |ein |eine |il |lo |una )?(.{2,60}?)[?.! ]*$/i;

  /* ---------- Inteligencia propia: la clave la guarda Android y nunca vuelve a esta página ---------- */
  const PREFERIDOS = { Groq: ['openai/gpt-oss-120b', 'llama-3.3-70b-versatile', 'openai/gpt-oss-20b'], Gemini: ['gemini-flash-latest', 'gemini-2.5-flash'], OpenRouter: [] };
  let hilo = [];
  function pedirIA(cuerpo, linea) {
    const id = String(++cuenta);
    const p = new Promise((bien, mal) => esperando.set(id, { bien, mal, linea, cruda: true }));
    p.id = id;
    P.ia(id, cuerpo ? JSON.stringify(cuerpo) : null);
    return p;
  }
  async function elegirModelo(menos) {
    const pro = P.proveedor();
    let texto = '';
    await pedirIA(null, l => { texto += l; });
    const hay = (JSON.parse(texto).data || []).map(x => String(x.id).replace(/^models\//, '')).filter(x => x !== menos && !/whisper|tts|guard|embed|image|vision|audio|live/.test(x));
    return PREFERIDOS[pro].find(x => hay.includes(x)) || hay.find(x => pro === 'OpenRouter' ? /:free$/.test(x) : /flash|gpt-oss|llama|qwen/.test(x)) || hay[0];
  }
  const FORMAS = 'pon una alarma mañana a las 7:30; temporizador de 10 minutos; recuérdame <texto> en 20 minutos; recuérdame <texto> mañana a las 17:00; llámame en 10 minutos; llama a <nombre>; manda un whatsapp a <nombre> diciendo <texto>; ' +
    'apunta <cosa> en la compra; apunta <cosa> en la lista de tareas; quita <cosa> de la compra; lista de la compra; lista de tareas; qué tiempo hace en <ciudad>; qué tiempo hace mañana; noticias de <tema>; noticias; enciende la linterna; apaga la linterna; ' +
    'llévame a <lugar>; abre <app> en el móvil; qué alarmas tengo; cuánto es 12 por 8';
  function guiaDeOtros() {
    const l = Idiomas.INGLES[lengua];
    return `You are Nimbo, the personal assistant of ${gusto.nombre || 'the user'}. Reply ONLY in ${l}, politely, with British manners and a touch of dry humour. Your answers are read aloud: be brief (one to three sentences unless asked for more), no lists, no markdown, no emojis. It is now ${new Date().toLocaleString('en-GB', { dateStyle: 'full', timeStyle: 'short' })}.${gusto.ciudad ? ' They live in ' + gusto.ciudad + '.' : ''} ` +
      `You run on their phone. If they ask for something from this list, reply with ONLY one line: ORDEN: followed by the sentence in Spanish, in exactly one of these forms, keeping names and texts in the user's own words: ${FORMAS}. For anything else just talk; you have no live data, so never invent it nor say you did something.`;
  }
  async function pensar(frase, t, alTexto) {
    const pro = P.proveedor();
    const guia = `Eres Nimbo, el asistente personal de ${gusto.nombre || 'quien te habla'}. Hablas en español de España, de usted, con educación británica y algo de humor seco. Tus respuestas se leen en voz alta: sé breve (una a tres frases salvo que pidan más), sin listas, sin markdown ni emojis. Ahora es ${new Date().toLocaleString('es-ES', { dateStyle: 'full', timeStyle: 'short' })}.${gusto.ciudad ? ' Vive en ' + gusto.ciudad + '.' : ''} Funcionas en su móvil sin PC: no puedes ejecutar acciones ni ver datos en directo desde aquí, así que nunca digas que has hecho algo ni inventes datos actuales.`;
    const mensajes = [{ role: 'system', content: lengua === 'es' ? guia : guiaDeOtros() }, ...hilo.slice(-10), { role: 'user', content: frase.slice(0, 2000) }];
    let modelo = gusto.modelo && gusto.modelo.pro === pro ? gusto.modelo.id : PREFERIDOS[pro][0] || await elegirModelo(), todo = '';
    const una = async () => {
      const p = pedirIA({ model: modelo, messages: mensajes, stream: true, max_tokens: 1500, temperature: 0.6, ...(/gpt-oss/.test(modelo) ? { reasoning_effort: 'low' } : {}) }, l => {
        if (!l.startsWith('data:') || l.includes('[DONE]') || turno !== t) return;
        let c;
        try { c = JSON.parse(l.slice(5)).choices?.[0]?.delta?.content; } catch (e) { return; }
        if (c) { todo += c; alTexto(c); }
      });
      t.id = p.id;
      await p;
    };
    try { await una(); }
    catch (e) {
      if (e.message !== 'modelo' || todo) throw e.message === 'modelo' ? new Error('La IA no responde ahora mismo.') : e;
      modelo = await elegirModelo(modelo);
      if (!modelo) throw new Error('Esa clave no tiene ningún modelo disponible.');
      try { await una(); } catch (f) { throw f.message === 'modelo' ? new Error('La IA no ha aceptado la petición.') : f; }
    }
    gusto.modelo = { pro, id: modelo }; guardar();
    if (todo) hilo = [...hilo, { role: 'user', content: frase }, { role: 'assistant', content: todo }].slice(-12);
    return todo;
  }

  /* ---------- Responder desde el móvil ---------- */
  const voces = new Map();
  function sintetizar(texto) {
    const id = String(++cuenta);
    return new Promise(bien => {
      const tope = setTimeout(() => { voces.delete(id); bien(''); }, 12000);
      voces.set(id, a => { clearTimeout(tope); bien(a); });
      P.sintetizar(id, texto);
    });
  }
  // La misma vía que la voz del PC, para que la esfera se mueva igual y suene parecido
  async function hablar(t, texto) {
    const audio = await sintetizar(texto);
    if (turno !== t) return;
    if (audio) await sonar(t, { audio, audio_type: 'audio/wav' }); else await decir(texto);
  }
  const conNombre = s => !gusto.nombre || s.length > 160 || s.includes(gusto.nombre) ? s : s.replace(/\s?[.?!](?=\s+[\p{Lu}¿¡]|\s*$)/u, x => `, ${gusto.nombre}${x}`);
  const nuevoTurno = () => ({ globo: null, texto: '', id: 0, cola: Promise.resolve(), fuentes: new Set(), fin: 0, completo: false });
  async function responderSolo(frase, suyo, orden) {
    const t = turno = nuevoTurno(), conVoz = gusto.voz || llamada, sabe = !P.proveedor() && lengua !== 'es' && frase.match(QUIEN);
    const hacer = suyo || orden && sinPC(orden) || sabe && (() => enciclopedia(sabe[1]));
    const pensando = hacer ? null : poner('el pensando');
    $('callar').hidden = false;
    estadoLlamada();
    const escribir = c => {
      if (pensando) pensando.remove();
      t.globo = t.globo || poner('el');
      t.texto += c;
      t.globo.textContent = t.texto.replace(/[*_#`]/g, '');
      subtitular(t.globo.textContent, 'el');
      charla.scrollTop = charla.scrollHeight;
    };
    try {
      if (hacer) {
        const r = await hacer();
        if (turno !== t) return;
        const texto = conNombre(T(r));
        escribir(texto);
        if (conVoz) t.cola = hablar(t, texto);
      } else if (P.proveedor()) {
        let trozo = '';
        const soltar = fin => {
          let m;
          while ((m = trozo.match(fin ? /^([\s\S]+)$/ : /^([\s\S]{12,}?[.!?…])\s/))) {
            const f = m[1].replace(/[*_#`]/g, '').trim();
            trozo = trozo.slice(m[0].length);
            if (f && conVoz) t.cola = t.cola.then(() => hablar(t, f)).catch(() => {});
          }
        };
        // Hasta saber si es una orden («ORDEN: …») no se escribe nada
        let junto = '', suelta = lengua === 'es';
        await pensar(frase, t, c => {
          junto += c;
          if (!suelta) { if (/^\s*(O(R(D(E(N:?)?)?)?)?)?$/.test(junto) || /^\s*ORDEN:/.test(junto)) return; suelta = true; c = junto; }
          escribir(c); trozo += c; soltar(false);
        });
        if (turno !== t) return;
        const mandada = !suelta && junto.match(/^\s*ORDEN:\s*(.+)/);
        if (mandada) {
          const f = delMovil(mandada[1].trim()) || sinPC(mandada[1].trim());
          const texto = conNombre(T(f ? await f() : 'Eso no sé hacerlo.'));
          if (turno !== t) return;
          escribir(texto);
          if (conVoz) t.cola = hablar(t, texto);
        } else soltar(true);
        if (!t.texto && turno === t) escribir(T('No he sabido qué responder.'));
      } else {
        const texto = T(P.emparejado() ? 'Para eso necesito su PC, o una clave de IA en Ajustes.' : 'Para hablar de cualquier cosa necesito una clave de IA gratuita. Le explico cómo en Ajustes.');
        escribir(texto);
        if (conVoz) t.cola = hablar(t, texto);
      }
    } catch (e) {
      if (turno !== t) return;
      if (pensando) pensando.remove();
      poner('el mal', e.message);
      if (conVoz) t.cola = t.cola.then(() => hablar(t, T(e.message)));
    }
    await t.cola.catch(() => {});
    t.completo = true;
    if (!t.fuentes.size) acabar(t);
  }

