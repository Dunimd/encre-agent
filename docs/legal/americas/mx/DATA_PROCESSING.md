# Procesamiento de Datos — México

**Última actualización:** 29 de diciembre de 2026 · **Versión:** 0.5.1

**Ámbito de aplicación:** Este documento describe cómo Dunimd trata los datos personales en la operación de Encre Agent y los demás servicios de Dunimd para usuarios en México, y complementa el [Aviso de Privacidad](PRIVACY.md). Para usuarios en México, esta versión en español es la aplicable y prevalece sobre cualquier traducción.

> **Documentos relacionados:** [Aviso de Privacidad](PRIVACY.md) · [Términos de Servicio](TERMS.md) · [Acuerdo de Usuario](USER_AGREEMENT.md) · [Privacidad de Menores](MINORS_PRIVACY.md) · [Directrices de Contenido](CONTENT_GUIDELINES.md)

## Índice

1. [Alcance, roles y relación con el Aviso de Privacidad](#1-alcance-roles-y-relación-con-el-aviso-de-privacidad)
2. [Arquitectura y flujos de datos](#2-arquitectura-y-flujos-de-datos)
3. [Categorías de datos y finalidades](#3-categorías-de-datos-y-finalidades)
4. [Procesamiento por servicio](#4-procesamiento-por-servicio)
5. [Telemetría, diagnósticos y opt-in](#5-telemetría-diagnósticos-y-opt-in)
6. [Encargados y terceros](#6-encargados-y-terceros)
7. [Transferencias internacionales](#7-transferencias-internacionales)
8. [Medidas de seguridad](#8-medidas-de-seguridad)
9. [Conservación y eliminación](#9-conservación-y-eliminación)
10. [Solicitudes de derechos](#10-solicitudes-de-derechos)
11. [Cambios y contacto](#11-cambios-y-contacto)

---

## 1. Alcance, roles y relación con el Aviso de Privacidad

1.1 Este documento describe el ciclo de vida del tratamiento de datos en los Servicios y complementa el [Aviso de Privacidad](PRIVACY.md). En caso de conflicto, prevalece el Aviso de Privacidad y, sobre todo, la LFPDPPP y su Reglamento.

1.2 **Roles:** respecto de los datos de cuenta, facturación, soporte y telemetría opcional, Dunimd actúa como **responsable**. Respecto de los datos que un cliente empresarial le confía para prestarle un servicio, Dunimd actúa como **encargado** conforme al contrato empresarial (DPA) aplicable.

1.3 **Arquitectura local-first:** Encre Agent procesa localmente las definiciones de agentes, prompts, respuestas, historial, memoria, ajustes, claves de API e integraciones. Dunimd no recibe esos datos por el uso local.

1.4 **DPA empresarial:** los clientes de Dunimd Enterprise, Dunimd Cloud o PiscesLx pueden suscribir un acuerdo de procesamiento de datos que detalle instrucciones, subencargados, medidas de seguridad y auditoría. En caso de conflicto con este documento, prevalece el DPA firmado.

1.5 **Marco legal:** LFPDPPP (texto consolidado publicado en el DOF el 20 de marzo de 2025), su Reglamento, la LFPC y la LGDNNA. Autoridad: Secretaría Anticorrupción y Buen Gobierno; consumo: PROFECO.

## 2. Arquitectura y flujos de datos

2.1 **Modo local (predeterminado):** el motor nativo en Rust (Encre Agent Core), la biblioteca de agentes en Python (Encre Agent Harness) y la aplicación de escritorio (Encre Agent Desktop) se ejecutan en el dispositivo. Los datos no salen del equipo.

2.2 **Funciones en la nube (opt-in):** cuando el usuario activa PiscesLx, Dunimd Cloud, la sincronización o una cuenta, los datos necesarios se transmiten por TLS 1.2 o superior a la infraestructura de Dunimd.

2.3 **Proveedores configurados por el usuario:** cuando el usuario conecta uno de los 53 proveedores de LLM, una de las 28 integraciones de chat o un complemento de los 256 disponibles, el contenido se transmite **directamente desde el dispositivo** al proveedor. Dunimd no actúa como intermediario ni recibe copia.

2.4 **Inferencia alojada:** en PiscesLx o Dunimd Cloud, los prompts y las respuestas **no se almacenan en servidores por defecto**. Los metadatos limitados son marcas de tiempo, identificadores de modelo, recuento de tokens, latencia y códigos de error.

2.5 **Telemetría:** desactivada por defecto; solo se envía si el usuario la activa expresamente. No incluye pulsaciones de teclado, capturas de pantalla, portapapeles ni historial completo.

2.6 **Soporte:** el usuario puede enviar voluntariamente registros, capturas o descripciones a Dunimd Support; tratamos solo lo necesario para atender la solicitud.

## 3. Categorías de datos y finalidades

| Categoría | Ejemplos | Finalidades | Base legal | Destinatarios |
|---|---|---|---|---|
| Cuenta | Nombre, correo, identificador | Crear y administrar la cuenta, autenticación | Contrato | Dunimd, proveedores de autenticación |
| Facturación | Plan, pagos, comprobantes | Cobro, facturación, obligaciones fiscales | Contrato y obligación legal | Procesadores de pago, autoridades fiscales |
| Soporte | Mensajes, diagnósticos adjuntos | Atención y mejora del soporte | Contrato / consentimiento | Dunimd Support |
| Telemetría opcional | Uso agregado, errores | Mejora del producto, fiabilidad | Consentimiento (opt-in) | Dunimd |
| Metadatos de inferencia | Timestamp, modelo, tokens, latencia, error | Operación, seguridad, facturación | Contrato | Dunimd |
| Seguridad | IP, agente de usuario, registros | Prevención de abuso, seguridad | Interés legítimo / obligación legal | Dunimd |
| Contenido local | Prompts, respuestas, historial, memoria | Uso local por el usuario | No aplica (en el dispositivo) | Ninguno (salvo acción del usuario) |

3.1 No recabamos datos sensibles en el uso ordinario. Si el usuario los introduce en un prompt, permanecen en su dispositivo salvo que active una función en la nube.

3.2 No vendemos datos personales ni los usamos para publicidad comportamental de menores.

## 4. Procesamiento por servicio

4.1 **Encre Agent:** procesamiento local-first. Los datos del usuario permanecen en el dispositivo. Solo se conecta a la nube si el usuario lo activa o configura un proveedor. Licencia Apache 2.0.

4.2 **PiscesLx:** alojamiento de LLM, ajuste fino e inferencia alojada. Trata datos de cuenta, facturación, metadatos de inferencia y, si el usuario envía datos para ajuste fino, el conjunto de datos correspondiente bajo el contrato aplicable. No usa contenido de clientes para entrenar modelos base sin opt-in separado.

4.3 **Dunimd Enterprise:** soluciones empresariales con contrato, DPA y configuración de seguridad específicos. Dunimd actúa como encargado respecto de los datos que el cliente le confía.

4.4 **StadionOS:** plataforma de sistemas operativos y entornos de ejecución. Trata datos de cuenta y telemetría opcional; los datos de ejecución permanecen en el entorno del cliente salvo configuración en contrario.

4.5 **Dunimd Cloud:** infraestructura y servicios gestionados. Trata datos de cuenta, facturación, registros de seguridad y metadatos operativos; el contenido depende de las funciones contratadas.

4.6 **Dunimd Studio:** herramientas de creación y desarrollo. Trata datos de cuenta, proyectos y telemetría opcional; los proyectos locales permanecen en el dispositivo del usuario.

4.7 **Dunimd Support:** atención al cliente. Trata datos de contacto, contenido de la solicitud y diagnósticos adjuntos, solo para resolver el caso y mejorar el soporte.

4.8 Las integraciones de chat y los complementos de terceros se rigen por la política del tercero; Dunimd no recibe el contenido transmitido directamente por el usuario.

## 5. Telemetría, diagnósticos y opt-in

5.1 La telemetría está **desactivada por defecto** y requiere una acción afirmativa del usuario (opt-in). Puede desactivarse en cualquier momento.

5.2 **No recabamos** pulsaciones de teclado, capturas de pantalla, contenido del portapapeles, historial completo de conversaciones, prompts ni respuestas en la telemetría.

5.3 Los diagnósticos incluyen, como máximo, tipo de dispositivo, versión de la aplicación, versión del sistema operativo, eventos de error y métricas de rendimiento agregadas.

5.4 La telemetría se usa para mejorar la fiabilidad, el rendimiento y la experiencia del usuario. No se usa para publicidad comportamental ni se vende.

5.5 El usuario puede revisar qué datos se envían y solicitar información escribiendo a dunimd@outlook.com.

## 6. Encargados y terceros

6.1 **Categorías de encargados:** alojamiento en la nube, procesamiento de pagos, autenticación, soporte, correo transaccional, seguridad y análisis de errores. Todos operan bajo contrato con obligaciones de confidencialidad, seguridad y uso limitado a instrucciones de Dunimd.

6.2 **Proveedores configurados por el usuario:** reciben el contenido directamente del dispositivo. Dunimd no es intermediario ni encargado en esa relación; el usuario contrata con el proveedor conforme a sus términos.

6.3 **Empresas:** los clientes empresariales pueden designar sus propios encargados y subencargados mediante el DPA.

6.4 **Lista de encargados:** el usuario o cliente puede solicitar la lista actualizada de categorías y ubicaciones de encargados escribiendo a dunimd@outlook.com con el asunto "Procesamiento de Datos".

6.5 **Autoridades:** podemos divulgar datos cuando lo exija una orden o requerimiento válido conforme a la ley mexicana, limitándonos a lo estrictamente necesario.

6.6 **Transferencia de negocio:** en una fusión, adquisición o reorganización, los datos pueden transferirse al sucesor bajo condiciones equivalentes y con aviso, conforme a la LFPDPPP.

## 7. Transferencias internacionales

7.1 **Modo local:** no existe transferencia internacional porque los datos permanecen en el dispositivo del usuario.

7.2 **Proveedores configurados por el usuario:** la transmisión es directa del dispositivo al proveedor, bajo decisión del usuario y la política del proveedor.

7.3 **Transferencias de Dunimd:** cuando utilizamos encargados fuera de México, lo hacemos con base legal válida conforme a la LFPDPPP y su Reglamento, mediante consentimiento cuando se requiera, cláusulas contractuales que impongan obligaciones de protección y evaluación del país de destino.

7.4 Informaremos las categorías de destinatarios y los países cuando la ley lo exija o el usuario lo solicite.

7.5 El usuario puede solicitar información sobre las transferencias que le afecten escribiendo a dunimd@outlook.com con el asunto "Privacidad".

## 8. Medidas de seguridad

8.1 **En tránsito:** TLS 1.2 o superior en todas las conexiones con la infraestructura de Dunimd.

8.2 **En reposo:** claves de API cifradas con AES-256-GCM; cifrado de discos y bases de datos en la infraestructura de Dunimd según la función.

8.3 **Acceso:** privilegios mínimos, autenticación reforzada para personal, segregación de funciones y revisión periódica de accesos.

8.4 **Auditoría:** registros de auditoría de accesos y cambios administrativos, conservados conforme a la sección 9.

8.5 **Vulnerabilidades:** gestión de parches, pruebas de seguridad y divulgación responsable conforme a nuestro [aviso de seguridad](../../../SECURITY.md).

8.6 **Incidentes:** ante una vulneración relevante, notificaremos sin dilación indebida a los titulares afectados y, cuando la ley lo exija, a la autoridad competente, con medidas de mitigación y recomendaciones.

8.7 **Usuarios:** deben proteger sus dispositivos, credenciales y copias de seguridad. Los datos almacenados solo en el dispositivo están bajo su control.

## 9. Conservación y eliminación

| Categoría | Periodo orientativo | Al vencer |
|---|---|---|
| Datos de cuenta | Duración de la relación | Eliminación o anonimización |
| Facturación | Hasta 5 años tras la relación, según obligaciones fiscales | Eliminación segura |
| Soporte | Hasta 3 años desde el cierre del ticket | Eliminación |
| Telemetría opcional | Hasta 12 meses | Agregación o eliminación |
| Metadatos de inferencia | Hasta 90 días | Eliminación |
| Registros de seguridad | Hasta 12 meses, salvo requerimiento legal | Eliminación |
| Copias de seguridad | Máximo 90 días adicionales | Eliminación segura |

9.1 Los datos locales se eliminan desde la propia aplicación o el dispositivo del usuario.

9.2 Las solicitudes de eliminación de datos en la nube se atienden conforme a la sección 10.

9.3 Las copias de seguridad no se usan para otras finalidades y se eliminan de forma segura al vencer el plazo.

## 10. Solicitudes de derechos

10.1 El usuario puede ejercer sus derechos **ARCO** (acceso, rectificación, cancelación y oposición), así como la limitación del uso, la portabilidad y la revocación del consentimiento, conforme al [Aviso de Privacidad](PRIVACY.md) y la LFPDPPP.

10.2 **Procedimiento:** envíe su solicitud a **dunimd@outlook.com** con el asunto "Privacidad", indicando nombre, medio de contacto, derecho solicitado y datos que permitan identificar la cuenta. Podemos solicitar verificación de identidad sin recabar más de lo necesario.

10.3 **Plazo:** responderemos en un máximo de **20 días hábiles**, ampliable hasta **10 días hábiles adicionales** por causas justificadas. Si procede, haremos efectiva la determinación dentro de los **15 días hábiles** siguientes.

10.4 **Reclamaciones:** si no está satisfecho, puede acudir a la Secretaría Anticorrupción y Buen Gobierno o, en materia de consumo, a PROFECO.

10.5 Las solicitudes empresariales pueden gestionarse mediante el DPA aplicable.

## 11. Cambios y contacto

11.1 Podemos actualizar este documento. Los cambios sustanciales se notificarán con al menos **30 días** de anticipación mediante aviso en la aplicación o por correo electrónico.

11.2 **Contacto:** dunimd@outlook.com (asunto "Procesamiento de Datos" o "Privacidad") · https://dunimd.com · Seguridad: [aviso de seguridad](../../../SECURITY.md).

11.3 **Idioma:** la versión en español prevalece para usuarios en México.

11.4 Este documento no constituye asesoría legal. La LFPDPPP y demás legislación mexicana obligatoria prevalecen sobre cualquier disposición de este documento.

---

*Este documento forma parte del [Acuerdo de Usuario](USER_AGREEMENT.md) y se lee junto con el Aviso de Privacidad; no constituye asesoría legal. La legislación local obligatoria prevalece sobre cualquier disposición de este documento.*
