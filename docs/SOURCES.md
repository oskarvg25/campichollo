# Fuentes y alcance de la búsqueda

## Qué consulta el agente por sí solo

- [Open Data Euskadi, Campings de Euskadi](https://opendata.euskadi.eus/catalogo/-/campings-de-euskadi/): catálogo abierto del Gobierno Vasco, con descarga JSON y frecuencia diaria. Probé la descarga y el recuento: 28 campings en el momento de la revisión inicial, ocho en Bizkaia. Sirve para localizar establecimientos, no contiene precios de reserva ni plazas por bungalow. La capacidad total del camping **no** se usa como capacidad de una unidad. Estos registros no generan avisos de ofertas.
- `agent/providers.json` admite catálogos JSON de proveedores que permitan a la vez la consulta automática y el uso de sus datos en este catálogo público. Empieza vacío: no he encontrado un proveedor comercial de precios de camping, hotel y vuelos cuya cobertura española y autorización pública y gratuita encajen. Sin un proveedor, la revisión diaria refresca el directorio, retira fichas caducadas o pendientes de revisión, conserva datos y publica el informe, pero **no rastrea precios comerciales ni descubre automáticamente promociones nuevas**.

## Qué se comprobó a mano el 8 de diciembre de 2026

Estas referencias son enlaces y resúmenes propios de las condiciones publicadas, no un volcado de páginas. No se verificó la disponibilidad para fechas ni se publicó una cotización. Las fichas continuas sin fecha de fin documentada tienen una fecha de revalidación; el agente las retira del catálogo si no se revalidan antes. Ese plazo técnico no es la caducidad anunciada por el comercio.

| Fuente primaria | Uso |
| --- | --- |
| [Guía Hirukide, p. 16](https://hirukide.com/wp-content/uploads/2026/01/guia-dtos2026-v2-paraweb.pdf#page=16) • [Turismo Euskadi](https://www.euskadi.eus/es/alojamientos/camping-leagi/web01-ejeduki/es/) • [Calendario del camping](https://www.campingleagi.com/) | Leagi, Bizkaia: 10 % en temporada baja y unidad de 6 plazas. Archivado: cerrado del 1 de noviembre de 2026 al 18 de marzo de 2027, sin reconfirmación del acuerdo de 2027. |
| [Peña Montañesa, promoción](https://www.penamontanesa.com/ofertas/familias-monoparentales-numerosas/) • [Bungalow familiar](https://www.penamontanesa.com/alojamientos/bungalow-5-personas/) | 8 % desde 7 noches, temporada 2026 con excepciones. Enlace a condiciones familiares del camping; puede no quedar fecha disponible. |
| [Mirador de Cabañeros](https://www.campingcabaneros.com/camping-con-bungalow.html) | Rocigalgo de 6 plazas; 5 % para familias numerosas y reserva anticipada de hasta 12 %, con sus condiciones separadas. |
| [Altomira, bungalows](https://www.campingaltomira.com/alojamientos.html) • [reserva anticipada](https://www.campingaltomira.com/inicio.html?noresponsive=1) | Espadán de 6 plazas; 10 % para familia numerosa con estancia mínima de 7 noches y una promoción general de hasta 12 % por antelación. |
| [Paradores · Hondarribia](https://paradores.es/es/reservas/ofertas/788/338) | 15 % a partir de dos noches, en alojamiento y desayuno para este hotel en particular. No confirma ocupación de 5 en una habitación. |
| [Iberia: familias numerosas](https://agencias.iberia.com/es-es/informacion-viaje/viajeros/familias-externa-numerosas/) | Bonificación general de vuelos nacionales en categoría general o especial. No equivale al precio de un vuelo ni confirma disponibilidad. |
| [EROSKI: campaña Hirukide](https://hirukide.com/actividades/vales-ahorro-eroski-club-2026/) • [Odeon Ballonti: cine en familia](https://hirukide.com/navidad26#cine) • [restauración](https://hirukide.com/wp-content/uploads/2026/01/guia-dtos2026-v3-paraweb.pdf#page=37) • [carburante](https://hirukide.com/wp-content/uploads/2026/02/guia-dtos2026-v3-paraweb-ok.pdf#page=97) | Comercios y actividades con vínculo publicado por Hirukide. No se presentan como acuerdos de un camping ni se incluyen negocios por la mera cercanía. |

## Qué queda fuera y por qué

- [Booking.com A15.2](https://www.booking.com/content/terms.en-gb.html): sus condiciones no permiten la automatización de su plataforma sin permiso escrito previo. No se consulta. Su [Demand API](https://developers.booking.com/demand/docs/) requiere afiliación autorizada y cuenta; no se presupone que esté disponible o permita conservar o republicar tarifas.
- [Pitchup API](https://docs.pitchup.com/api/): integración autorizada para el gestor de un camping y sus propios datos, con clave. No hay acceso público a todos los precios.
- [JetCamp](https://www.jetcamp.com/en/content/affiliates/) anuncia feeds para afiliados, no un feed público de ofertas sin registro o acuerdo; no se ha activado.
- Campings, Hirukide, Webcampista, aerolíneas y comparadores: no se automatizan sus páginas comerciales o formularios sin permiso verificado. La mera visibilidad pública de sus páginas no es autorización para rastreo. No se recuperan ofertas tras inicio de sesión, no se saltan CAPTCHAs ni se emiten reservas. Si el proveedor ofrece una API o un feed autorizado para el uso concreto, se puede plantear el conector.
- Sin un origen, destino, fechas y fuente autorizada, no se publica una tarifa concreta de un vuelo. No hay scraping de motores de reserva.

## Cómo habilitar un proveedor autorizado

Solo si se permite explícitamente consultar y republicar los datos en un repositorio público, añade una fuente a `agent/providers.json` con `{"id":"camping-autorizado","country":"ES","url":"https://…/offers.json","authorized":true}`. Sin contrato y feed compatibles no hay que poner `authorized` a `true`. Un proveedor que sea propietario de sus datos puede mantener su propio JSON; no necesita contratar un servicio para generarlo.

El JSON de entrada debe tener `version:1`, un array `offers` y opcionalmente `partners`. Una oferta requiere `id,title,camping,province,region,url,source`, categoría `camping` (por defecto), `hotel`, `vuelo` u `otros`, y capacidad demostrable de un solo bungalow si es camping. Utiliza IDs estables para una misma unidad y producto desde la fuente. `familyDiscount` sirve para filtrar, no es obligatorio. Una oferta con precio requiere `price,currency:"EUR",priceUnit` (`noche`, `estancia`, `trayecto` o `persona`) y un `termsKey` invariable que identifique ocupación, fechas e impuestos, incluyendo condiciones de cancelación cuando proceda. El agente no debe inferir que una rebaja de marketing es una bajada del precio observado. Solo compara la misma oferta y las mismas condiciones.

Para claves de acceso: no se incluyen en el repositorio ni en la APK. Se permite configurar `tokenEnv` como **nombre** de una variable de entorno suministrada a la tarea desde Secrets de GitHub. Por defecto no hay ninguna clave. Añadir la variable al paso en el flujo, solamente tras verificar el contrato y el precio del servicio.

## Ejecución, historial y límites

- GitHub Actions ejecuta a las 06:23 de Madrid todos los días, en la rama por defecto, con opción manual. Una ejecución puede retrasarse por carga de GitHub; no es búsqueda continua en tiempo real. En repositorios públicos, GitHub puede desactivar flujos programados por inactividad del proyecto; se puede reactivar y lanzar manualmente. [Documentación de la programación](https://docs.github.com/actions/using-workflows/events-that-trigger-workflows#schedule).
- Comandos reproducibles: `python3 -m unittest discover -s agent -p 'test_*.py'` y `python3 agent/update.py --data-dir /tmp/prueba-campings`. Puedes añadir `--no-directory` para aislar las pruebas de la red.
- `data/offers.json` tiene catálogo, comercios asociados, novedades y resumen. `data/history.json` exporta los últimos datos conocidos de cada oferta, todas las alertas generadas y los resúmenes de ejecución. `data/history.sqlite3` guarda cada observación de proveedores con sus datos completos, primera/última comprobación, ofertas expiradas, eventos y resultados diarios. No contiene correo, favoritos, claves, ni preferencias del teléfono.
- Si falla una API, se conservan las últimas fichas observadas de esa fuente y se marca el fallo en el informe. No se reutiliza el precio como si se hubiera observado ese día. Si expira la ficha, se retira de ofertas aunque no haya conexión al proveedor. No se contacta a comercios para activar fuentes.

## Radar de publicaciones cada diez minutos

- **Hirukide y FANUCOVA**: sus webs anuncian un canal RSS público. El radar solo consulta esos canales, no copia su contenido completo ni entra a zonas de socios.
- **Turismo Asturias**: consulta el canal oficial RSS de Ofertas. Los anuncios antiguos o genéricos no se presentan como ofertas actuales.
- **FEFN**: su web de ofertas y el Club se mantienen como [consulta manual](https://familiasnumerosas.org/ofertas-y-beneficios/). La URL de RSS probada devolvió la portada HTML, no un canal. No se automatizan consultas privadas ni se presume permiso por ser una página pública.
- **Campings y transportes**: Euskadi Open Data sigue como directorio, no como tarifa. Los convenios y descuentos publicados de Stel, Zumaia y Renfe se añaden con enlaces oficiales. No se extrae su inventario de reservas ni se asume disponibilidad para una fecha.
- El radar identifica publicaciones posibles y guarda título, fuente, enlace y fechas en `data/discoveries.json`. Es un archivo aparte del catálogo de ofertas comprobadas. No guarda precios deducidos ni hace comparaciones de precios de reservas.
- Las alertas de Telegram son solo para entradas RSS recientes con un descuento concreto, que encajen con los filtros y que no requieran confirmar plazas de camping. Un camping no pasa al catálogo de ofertas sin evidencia de al menos cinco plazas por alojamiento. Los informes programados a las 06:23 y las 12:00 son independientes de estas alertas.

Para que un canal autorizado ofrezca un precio apto para los filtros de viaje, puede enviar `travelStart` y `travelEnd` como fechas ISO (AAAA-MM-DD), `partySize` (personas de la cotización), `totalPrice` (importe total publicado para las personas, fechas y condiciones de esa cotización) y `currency: "EUR"`. No se estima el total a partir de tarifas por noche, por persona o «desde». Si no se sabe el importe total, se deja sin completar. Ninguno de los descuentos manuales implica plaza disponible en un día concreto.

## Campings de 3, 4 y 5 estrellas

El agente consulta los registros abiertos de [Cataluña](https://analisi.transparenciacatalunya.cat/Turisme/Establiments-d-allotjament-tur-stic-inscrits-al-Re/t2h3-cgys), [Navarra](https://datos.gob.es/es/catalogo/a15002917-campamentos-de-turismo-campings-en-activo-del-registro-de-turismo-de-navarra1) y la [Comunitat Valenciana](https://datos.gob.es/es/catalogo/a10002983-datos-de-turismo-sobre-campings-en-la-comunitat-valenciana) al actualizar el catálogo. Son registros, no sistemas de reservas. El directorio `data/campings-prioritarios.json` da prioridad a Tarragona y conserva la categoría registrada. En Euskadi el registro distingue categorías, no estrellas; se incluyen por separado sin convertirlas. No se reutilizan teléfonos, correos, direcciones ni capacidad global para deducir plazas por bungalow.

El radar de diez minutos suma el [RSS de Camping La Pineda](https://campinglapineda.com/feed/) y el [RSS de la federación valenciana](https://www.campingscomunidadvalenciana.es/feed/). Identifica La Pineda como camping de tres estrellas por su número de registro. Sus avisos de camping quedan pendientes de la verificación de una unidad apta para cinco o más. Sin canal autorizado confirmado, las webs comerciales de Stel, Alannia, Samay, Tamarit y otros campings se consultan manualmente para fichas verificadas, no cada diez minutos.
