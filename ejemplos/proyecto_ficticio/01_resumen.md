# Proyecto ficticio: «RiegoSmart» — riego automático para huertas urbanas

Proyecto inventado para probar el apuntador. No describe ningún trabajo real.

## Problema
Las huertas urbanas pequeñas (menos de 20 m²) desperdician agua porque se riegan por horario fijo,
sin mirar el clima ni la humedad del suelo. En el piloto se midió un desperdicio medio de 38 %.

## Solución
Un nodo con un sensor capacitivo de humedad, un microcontrolador ESP32 y una electroválvula.
Un modelo de regresión logística decide si regar usando humedad, temperatura y probabilidad de lluvia.
El nodo envía datos cada 10 minutos por Wi-Fi a un panel sencillo.

## Resultados del piloto (8 semanas, 12 huertas)
- Ahorro de agua: 31 % frente al riego por horario.
- Precisión del modelo de decisión: 0,91; exactitud sobre 1 920 decisiones etiquetadas a mano.
- Costo por nodo: 18 USD en componentes.
- Fallos: 2 de 12 nodos perdieron Wi-Fi más de un día.

## Limitaciones
- El sensor capacitivo se descalibra tras unas 6 semanas en suelo muy ácido.
- El piloto fue en una sola ciudad y una sola estación del año.
