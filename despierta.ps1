# Reconoce "Nimbo, despierta" con el reconocedor de voz de Windows, sin internet.
# Recibe frases cortas de clap_launcher.py por la entrada (PCM 16 kHz en base64) y contesta si o no, con la nota.
param([string]$idioma = 'es')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
# Cada idioma necesita su reconocedor en Windows (Configuracion, Hora e idioma, Voz). Si falta, se usa el espanol
$motores = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
$cual = $motores | Where-Object { $_.Culture.TwoLetterISOLanguageName -eq $idioma } | Select-Object -First 1
if (-not $cual) { $idioma = 'es'; $cual = $motores | Where-Object { $_.Culture.TwoLetterISOLanguageName -eq 'es' } | Select-Object -First 1 }
if (-not $cual) { exit 3 }
$es = $cual.Culture
$verbo = @{ en = 'wake up'; fr = 'reveille toi'; pt = 'acorda'; de = 'wach auf'; it = 'svegliati' }[$idioma]
$motor = New-Object System.Speech.Recognition.SpeechRecognitionEngine $es
$nombres = 'nimbo', 'ninbo', 'nimvo'
$frases = foreach ($n in $nombres) { "$n despierta"; "$n despierta ya"; "$n despiertate"; "despierta $n"; "despierta ya $n"; "oye $n despierta"; "hola $n despierta" }
if ($verbo) { $frases = foreach ($n in $nombres) { "$n $verbo"; "$verbo $n" } }
$opciones = New-Object System.Speech.Recognition.Choices
$opciones.Add([string[]]$frases)
$regla = New-Object System.Speech.Recognition.GrammarBuilder
$regla.Culture = $es
$regla.Append((New-Object System.Speech.Recognition.GrammarBuilder $opciones), 1, 3)     # tambien repetida seguida
$llamada = New-Object System.Speech.Recognition.Grammar $regla
$llamada.Name = 'llamada'
$motor.LoadGrammar($llamada)
# El dictado compite con la llamada: cualquier otra frase se parece mas a el
$resto = New-Object System.Speech.Recognition.DictationGrammar
$resto.Weight = 0.4
$motor.LoadGrammar($resto)
# Frases parecidas que no deben abrirlo
$parecidas = New-Object System.Speech.Recognition.Choices
$parecidas.Add([string[]]$(if ($verbo) { $verbo, "mama $verbo", "$verbo mama" } else { 'ya estoy despierta', 'estoy despierta', 'ya esta despierta', 'carlos despierta', 'mama despierta' }))
$regla2 = New-Object System.Speech.Recognition.GrammarBuilder
$regla2.Culture = $es
$regla2.Append($parecidas)
$trampa = New-Object System.Speech.Recognition.Grammar $regla2
$trampa.Name = 'parecida'
$motor.LoadGrammar($trampa)
$formato = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo 16000, ([System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen), ([System.Speech.AudioFormat.AudioChannel]::Mono)
[Console]::Out.WriteLine('listo'); [Console]::Out.Flush()
while ($null -ne ($linea = [Console]::In.ReadLine())) {   # al cerrarse el detector, acaba
    $si = 'no'
    try {
        $audio = New-Object IO.MemoryStream (, [Convert]::FromBase64String($linea))
        $motor.SetInputToAudioStream($audio, $formato)
        # Una frase con pausas llega en varios trozos: basta con que uno sea la llamada
        while ($si -notlike 'si*' -and ($r = $motor.Recognize())) {
            $nota = [math]::Round($r.Confidence, 2).ToString([Globalization.CultureInfo]::InvariantCulture)
            if ($r.Grammar.Name -eq 'llamada') { $si = $(if ($r.Confidence -ge 0.36) { "si $nota" } else { "casi $nota" }) }
            # Al dictado, "Nimbo" le suena a otros nombres
            elseif ($r.Text -match '^(oye |hola )?(nimbo|ninbo|limbo|bimbo|nimbus) despierta(te)?( ya)?$') { $si = "si dictado $nota" }
            elseif ($r.Text -match 'despiert') { $si = "casi dictado $nota" }
        }
    } catch { }
    [Console]::Out.WriteLine($si); [Console]::Out.Flush()
}
