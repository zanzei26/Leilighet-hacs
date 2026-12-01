# Endringslogg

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
