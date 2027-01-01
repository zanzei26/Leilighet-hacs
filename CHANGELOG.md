# Endringslogg

## Ikke utgitt
- Er inneværende måned sperret i regnskapssensoren, kan leietakersiden vise en foreløpig snittpris og kostnad hittil, merket «Foreløpig pris» og med en kort forklaring. Prisen leses fra `sensor.strom_forelopig_snittpris_denne_maneden`. Finnes ikke sensoren, eller har den ikke et gyldig tall, viser siden strek som før. Bare visning: sensorene, øyeblikksbildene, oppgjør, e-post, PDF og sperre leser ikke den foreløpige prisen.

## 0.4.9
- Leietakersiden har fått «Brukes nå» og tre grafer, på samme side og med samme lenke som før. Alt er tegnet som innebygde SVG-figurer, uten JavaScript og uten eksterne ressurser, og følger lys og mørk modus.
- **Brukes nå** står rett under «Betaling» og over «Denne måneden – hittil»: leilighetens effekt akkurat nå (sensoren «Effekt», W eller kW, enheten leses fra sensoren), med klokkeslettet for målingen. Er elbil-laderen på og har en effektsensor, legges den til, og «Herav elbil-lader» vises når den bruker strøm. Mangler en måling, står det «Ingen måling akkurat nå» (eller en kort forklaring på at tallet er ufullstendig). Tallet leses fra sensorene hver gang siden lastes, og siden laster seg selv på nytt hvert minutt.
- **Effekt siste 24 timer:** gjennomsnitt per hele time (kW) fra Home Assistants timesstatistikk.
- **Forbruk per dag:** kWh per dag gjennom måneden som stolper, regnet som forskjellen i målerstand mellom hver midnatt (i dag så langt, lysere og stiplet).
- **Samlet forbruk:** akkumulert kWh fra den 1. til nå, med en akse som dekker hele måneden. Det er ingen prognose: kurven slutter der dagen er. Sluttverdien er målerstand nå minus lagret målerstand ved månedsskiftet, den samme som «Hittil» bruker for leiligheten.
- Hull i dataene tegnes som hull. Manglende timer og dager blir ikke interpolert, linjen deles der verdier mangler, og under hver graf står en kort tekst (høyeste verdi, gjennomsnitt, antall timer eller dager som mangler). Finnes det ingen data, forklarer siden det i stedet for å tegne en tom graf.
- Grafene viser bare leilighetens måler. Elbil-laderen er ikke med i dem (det står under grafene når laderen er på), men er med i «Brukes nå».
- Statistikken hentes høyst hver femte minutt og ligger i en buffer, med tidsgrense på 5 sekunder. Feiler eller henger statistikken, beholdes forrige buffer i opptil tre timer, og siden bygges likevel. Den timelige filen i `www` bruker samme tegning som siden som leveres.
- **Ny valgfri innstilling «Laderens effekt nå»** under Datakilder: en sensor som viser laderens effekt (W eller kW), for eksempel «Effekt» fra Easee. «Laderens teller» er en energiteller i kWh og kan ikke brukes til dette. Feltet tas bare med når laderen er slått på, og kan tømmes. Uten det vises «Brukes nå» for leiligheten alene.
- Uendret: beregning, grenser, sperre, e-post, PDF og alt annet leietaker får tilsendt.

## 0.4.8
- Godkjenning av et stoppet oppgjør viser nå det som faktisk sendes. Bekreftelsesvinduet i Reparasjoner viser regnestykket (kWh × snittpris = beløp), forfallsdato og hvorfor oppgjøret stoppet. Tallene hentes når vinduet åpnes, ikke fra saken, som kan være eldre. Er oppgjøret allerede sendt (for eksempel godkjent et annet sted mens vinduet sto åpent), avbrytes vinduet og ingenting sendes på nytt. Det er fortsatt ingen knapp som sender uten å spørre først.
- Saken i Reparasjoner-listen viser de samme tallene.
- Mobilvarslene som har en fiksbar sak i Reparasjoner (venter på godkjenning, e-post feilet, oppgjør ikke laget) åpner Reparasjoner når du trykker på dem. Godtar ikke varslingstjenesten lenken (skjemafeil, tjenestefeil eller `TypeError`), sendes varselet likevel, uten lenke. Andre varsler er som før.
- Uendret: beregning, grenser og e-posten til leietaker.

## 0.4.7
- Prisen i månedsanslaget er husets forventede snittpris for måneden (husets kostnadsprognose ÷ forventet kWh) når den finnes og ligger innenfor grensene for snittpris, ellers forrige periodes snitt som før. De tre første døgnene brukes fortsatt forrige periodes snitt. Ny valgfri innstilling «Husets kostnadsprognose» (standard `sensor.jarvis_stromkostnad_prognose`, attributtet `kwh_prognose`), som kan tømmes. Nye attributter `estimat_pris` og `estimat_pris_kilde` (`husets_prognose` / `forrige_periode`), og siden forklarer hvilken pris som er brukt. Bare visning: oppgjør, e-post, PDF og sperre er uendret.

## 0.4.6
- Månedsestimatet bygger på leilighetens egen takt (forbruk hittil fra måleren ÷ medgått tid × månedens lengde, i timer) fra og med 72 timer ut i måneden. De tre første døgnene, og uten målerstand ved månedsskiftet, brukes forrige periode × husets endring som før. Prisen er forrige periodes snitt. Nytt attributt `estimat_metode` (`takt`, `forrige_periode`, `ingen`). Bare visning: oppgjør, e-post, PDF og sperre er uendret.

Eldre versjoner: se commit-meldingene.
