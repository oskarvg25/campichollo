# Informe diario privado de Campichollo

GitHub Actions ejecuta la revisión una vez al día, a las 06:23 (hora peninsular, con posible retraso de GitHub). Envía un mensaje tanto si hay ofertas nuevas o bajadas de al menos el 10 % como si no cambió nada. Si la revisión o la publicación fallan, el mensaje indica que no se pudo comprobar. No necesita que Android esté encendido. Si no hay proveedor autorizado de precios en directo, el mensaje lo deja claro.

## Enlazar tu chat con tu propio bot (una vez publicado el proyecto)

1. En Telegram abre [@BotFather](https://t.me/BotFather), escribe `/newbot` y sigue sus pasos. Elige un nombre y un usuario que termine en `bot`. BotFather dará una clave para el bot. Usa un bot nuevo, no uno conectado a otro servicio.
2. En [los secretos de Actions de Campichollo](https://github.com/oskarvg25/campichollo/settings/secrets/actions), elige **New repository secret**. Nombre: `TELEGRAM_BOT_TOKEN`. Valor: la clave de BotFather. No publiques ni pegues la clave en chats, archivos, enlaces o comentarios.
3. En la misma página añade `TELEGRAM_PAIRING_CODE` con una cadena aleatoria y privada de al menos 20 caracteres (letras, números, guion o guion bajo). Puedes usar el generador de un gestor de contraseñas.
4. Abre tu nuevo bot en Telegram, pulsa **Iniciar** y envíale en privado `/enlazar TU_CÓDIGO`, sustituyendo `TU_CÓDIGO` por el valor anterior.
5. En GitHub entra en **Actions → Actualizar ofertas de camping → Run workflow**. Marca `enlazar_telegram` y vuelve a pulsar **Run workflow**. El bot te responderá por privado con tu identificador de chat si se emparejó correctamente. Hazlo dentro de las 24 horas siguientes al mensaje al bot.
6. Guarda ese identificador como **New repository secret** con el nombre `TELEGRAM_CHAT_ID`, y borra `TELEGRAM_PAIRING_CODE`.
7. Ejecuta el mismo flujo otra vez, ahora **sin** marcar `enlazar_telegram`. Comprueba que te llega el informe. Un flujo correcto comprueba que Telegram aceptó el mensaje; abrir Telegram verifica que llegó al chat correcto.

Si ya conoces tu identificador de chat privado y has pulsado **Iniciar**, solo necesitas los secretos `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`; no hace falta el código de enlace.

No hay que reinstalar la APK. Solo se envían informes a ese chat, no se aceptan reportes de terceros. Las notificaciones del móvil en la app siguen siendo independientes. Los repositorios públicos inactivos pueden perder la programación automática; comprueba el historial de Actions si dejan de llegar mensajes.

## Usar los filtros elegidos en la app (desde la APK 1.0.1)

1. En **Ofertas** elige la comunidad, provincia, tipo de oferta, filtro de familia numerosa y, si quieres, escribe una búsqueda. En **Ajustes** puedes elegir qué zona debe aparecer primero.
2. En **Ajustes → Compartir filtros con Telegram** selecciona Telegram y el chat privado con tu bot de Campichollo. Comprueba el destinatario antes de enviar.
3. Mantén pulsado el mensaje de filtros que acabas de enviar y elige **Fijar**. Deja ese mensaje como el último fijado. El bot usará esos filtros en cada revisión.
4. Si cambias de filtros en Campichollo, vuelve a compartirlos y fija el nuevo mensaje. Cambiarlos en el móvil no cambia el informe hasta que compartas la selección. Los filtros, incluido el texto de búsqueda, permanecen en ese chat privado; no se escriben en el GitHub público. No se incluyen los favoritos ni los filtros de la pestaña Comercios.

Si el bot no encuentra filtros válidos fijados, el informe completo indica que muestra todo el catálogo. Las alertas del radar siguen esperando filtros fijados.

## Añadir un segundo chat privado sin sustituir el primero

1. Crea un nuevo secreto temporal `TELEGRAM_PAIRING_CODE` con un código aleatorio de al menos 20 caracteres. Desde la cuenta adicional abre el mismo bot, pulsa **Iniciar** y envíale `/enlazar TU_CÓDIGO`. Ejecuta el flujo con `enlazar_telegram` marcado.
2. El bot responde a ese chat con su identificador. En GitHub crea `TELEGRAM_SECOND_CHAT` con el formato `@usuario:número` (por ejemplo `@ejemplo:12345`, usa los tuyos). Deja `TELEGRAM_CHAT_ID` intacto y borra el secreto temporal.
3. Ejecuta el flujo sin marcar `enlazar_telegram` para probar ambos envíos. El informe usa los filtros fijados en el chat principal. El bot comprueba el nombre de usuario del chat adicional antes de enviarle nada. Si ambas configuraciones indican el mismo chat, solo se envía un mensaje.

Los dos informes programados incluyen también el listado completo de ofertas vigentes que coinciden con los filtros del chat principal, aunque no sean nuevas. Si el listado es largo se divide en varios mensajes. Los avisos del radar son independientes y solo salen cuando detecta una novedad que cumple los criterios.
