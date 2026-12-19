# Plan: cómo hacerlo

Detalle de la rama "Plan" de `prepare`. Léelo cuando la zona sea cara o irreversible. **Antes de la primera edición**, y con el modo plan de la herramienta si lo tiene.

## 1. Busca lo que ya existe

Los componentes compartidos del proyecto y alguna pantalla parecida. Reutilizar antes que crear.

**En un arreglo, lee antes el flujo entero:** quién llama a lo que vas a tocar y con qué datos, hasta el origen. El plan cita lo que encontraste (fichero y función) y, si el ticket numera sus puntos, su número (en una sesión real, un plan con el punto equivocado y una premisa falsa costó dos vueltas).

## 2. Escribe el plan, de 10 a 20 líneas y sin código

```
OBJETIVO: <una línea; si vienes de la entrevista, su "Qué">
PASOS (en orden de capas, quita las que no apliquen):
1. migración             → ficheros · cómo se comprueba
2. modelo                → …
3. endpoint (permiso)    → …
4. plantilla             → …
5. código del front      → …
6. estilos               → …
REUTILIZA: <componentes compartidos o código que ya existe>
NO SE TOCA: <lo que queda fuera>
PRUEBA: <qué demuestra que está hecho; si no se puede comprobar, no está definido>
RIESGOS: <qué otra pantalla puede romper>
VUELTA ATRÁS: <solo si es irreversible: cómo se deshace y qué ejecuta el usuario>
```

Enséñalo como lista Markdown, no dentro de un bloque de código (en OpenCode el bloque se corta). Cada paso se tiene que poder comprobar (el sensor, la pantalla, una consulta), sin "ya se verá".

## 3. Repásalo contra el proyecto

¿Reutiliza componentes compartidos?; la caché de cada CSS o JS tocado; textos visibles traducibles; el permiso del endpoint, el mismo que el de su pantalla; una migración si hay datos nuevos; los estados vacío, carga y error; móvil. <!-- TUNE: qué más se suele olvidar en tu proyecto. -->

**Si el cambio bloquea tráfico** (un filtro por IP o por cabecera, un permiso global, un middleware): lista antes quién llama desde fuera (un servidor de informes, webhooks, pasarelas de pago, integraciones, la monitorización) y que salga primero en modo observar (en una sesión real un filtro tumbó todos los PDF: el servidor de informes no estaba en la lista).

## 4. Repásalo contra la petición

Punto por punto: ni de más ni de menos.

## 5. Enséñalo y espera un sí claro

Como en la entrevista. Ni código ni ediciones en ese turno.

## Mientras lo haces y al acabar

- **Un paso cada vez:** compruébalo como dice el plan antes de empezar el siguiente. Si falla, se arregla ahí, no al final.
- Si un paso cambia, dilo antes de seguir.
- **Al acabar, repasa lo hecho contra los PASOS:** cada cosa en el sitio que dice el plan; si algo ha quedado en otro, dilo antes de cerrar.
- Al cerrar, el OBJETIVO y los ficheros del plan son el alcance y la intención que le pasas al `reviewer`.

## Señales de alarma

- Código en el plan, pasos tipo "ajustar lo que haga falta" o sin forma de comprobarlos.
- Un componente nuevo sin haber mirado lo compartido.
- Editar antes del sí.
- Planificar lo que no duele: lo de «casi nada» se hace directo.
