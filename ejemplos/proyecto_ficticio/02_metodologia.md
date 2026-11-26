# RiegoSmart — metodología y preguntas probables

## Datos
Lecturas cada 10 minutos durante 8 semanas. Se descartó 4 % por valores fuera de rango (humedad < 0 % o > 100 %).
Las etiquetas «regar / no regar» las puso a mano una persona experta en huertas.
Partición: 70 % entrenamiento, 15 % validación, 15 % prueba, separando por huerta para evitar fuga de datos.

## Modelo
Regresión logística con tres variables: humedad del suelo, temperatura y probabilidad de lluvia a 3 horas.
Se eligió por ser explicable y correr en el propio ESP32. Un bosque aleatorio dio 0,93 pero no cabía en memoria.

## Preguntas probables
- ¿Por qué regresión logística y no una red neuronal? Por explicabilidad, poca memoria y pocos datos.
- ¿Cómo evitaron la fuga de datos? Separando la partición por huerta, no por fila.
- ¿Qué haría con más tiempo? Probar en otra estación del año y recalibrar el sensor automáticamente.
- ¿Cuál es el principal riesgo? La deriva del sensor en suelo ácido.
