"""The words of every email and of every notice for a telephone, in the five languages. A test checks that none is missing."""

HELLO = {"es": "Hola:", "en": "Hello,", "de": "Hallo,", "tr": "Merhaba,", "it": "Ciao,"}

# kind -> language -> (subject, text, button). A notice for a telephone is the subject and the first paragraph.
TEXTS = {
    "verify_email": {
        "es": (
            "Verificá tu cuenta de GastroScheduler",
            "Para verificar tu cuenta de GastroScheduler, abrí este enlace y escribí la contraseña que elegiste.\n\nSi no creaste esta cuenta, ignorá este mensaje.",
            "Verificar mi cuenta",
        ),
        "en": (
            "Verify your GastroScheduler account",
            "To verify your GastroScheduler account, open this link and enter the password you chose.\n\nIf you did not create this account, ignore this message.",
            "Verify my account",
        ),
        "de": (
            "Bestätige dein GastroScheduler-Konto",
            "Um dein GastroScheduler-Konto zu bestätigen, öffne diesen Link und gib dein gewähltes Passwort ein.\n\nWenn du dieses Konto nicht erstellt hast, ignoriere diese Nachricht.",
            "Konto bestätigen",
        ),
        "tr": (
            "GastroScheduler hesabınızı doğrulayın",
            "GastroScheduler hesabınızı doğrulamak için bu bağlantıyı açın ve seçtiğiniz şifreyi yazın.\n\nBu hesabı siz oluşturmadıysanız bu mesajı dikkate almayın.",
            "Hesabımı doğrula",
        ),
        "it": (
            "Verifica il tuo account GastroScheduler",
            "Per verificare il tuo account GastroScheduler, apri questo link e scrivi la password che hai scelto.\n\nSe non hai creato tu questo account, ignora questo messaggio.",
            "Verifica il mio account",
        ),
    },
    "reset_password": {
        "es": (
            "Elegí una contraseña nueva",
            "Alguien pidió cambiar la contraseña de tu cuenta de GastroScheduler. El enlace sirve una sola vez, durante {minutes} minutos.\n\nSi no fuiste vos, ignorá este mensaje: tu contraseña no cambia.",
            "Elegir una contraseña",
        ),
        "en": (
            "Choose a new password",
            "Someone asked to change the password of your GastroScheduler account. The link works only once, for {minutes} minutes.\n\nIf it was not you, ignore this message: your password does not change.",
            "Choose a password",
        ),
        "de": (
            "Wähle ein neues Passwort",
            "Jemand hat angefordert, das Passwort deines GastroScheduler-Kontos zu ändern. Der Link funktioniert nur einmal, {minutes} Minuten lang.\n\nWenn du das nicht warst, ignoriere diese Nachricht: Dein Passwort bleibt gleich.",
            "Passwort wählen",
        ),
        "tr": (
            "Yeni bir şifre seçin",
            "Birisi GastroScheduler hesabınızın şifresini değiştirmek istedi. Bağlantı yalnızca bir kez ve {minutes} dakika boyunca geçerlidir.\n\nBunu siz istemediyseniz bu mesajı dikkate almayın: şifreniz değişmez.",
            "Şifre seç",
        ),
        "it": (
            "Scegli una nuova password",
            "Qualcuno ha chiesto di cambiare la password del tuo account GastroScheduler. Il link funziona una sola volta, per {minutes} minuti.\n\nSe non l'hai chiesto tu, ignora questo messaggio: la tua password non cambia.",
            "Scegli una password",
        ),
    },
    "invitation": {
        "es": (
            "Tu acceso para ver tus turnos",
            "{company} usa GastroScheduler para organizar los turnos. Abrí este enlace para elegir tu contraseña y ver los tuyos desde el celular. El enlace sirve durante {days} días.\n\nSi no trabajás ahí, ignorá este mensaje.",
            "Ver mis turnos",
        ),
        "en": (
            "Your access to see your shifts",
            "{company} uses GastroScheduler to plan shifts. Open this link to choose your password and see yours on your phone. The link works for {days} days.\n\nIf you do not work there, ignore this message.",
            "See my shifts",
        ),
        "de": (
            "Dein Zugang zu deinen Schichten",
            "{company} plant die Schichten mit GastroScheduler. Öffne diesen Link, um dein Passwort zu wählen und deine Schichten auf dem Handy zu sehen. Der Link gilt {days} Tage.\n\nWenn du dort nicht arbeitest, ignoriere diese Nachricht.",
            "Meine Schichten ansehen",
        ),
        "tr": (
            "Vardiyalarınızı görmek için erişiminiz",
            "{company}, vardiyaları GastroScheduler ile planlıyor. Şifrenizi seçmek ve vardiyalarınızı telefonunuzda görmek için bu bağlantıyı açın. Bağlantı {days} gün geçerlidir.\n\nOrada çalışmıyorsanız bu mesajı dikkate almayın.",
            "Vardiyalarımı gör",
        ),
        "it": (
            "Il tuo accesso per vedere i tuoi turni",
            "{company} usa GastroScheduler per organizzare i turni. Apri questo link per scegliere la password e vedere i tuoi dal telefono. Il link vale {days} giorni.\n\nSe non lavori lì, ignora questo messaggio.",
            "Vedi i miei turni",
        ),
    },
    "change_email": {
        "es": (
            "Confirmá tu nueva dirección de email",
            "Para usar esta dirección en tu cuenta de GastroScheduler, abrí este enlace. Sirve durante {minutes} minutos.\n\nSi no lo pediste, ignorá este mensaje.",
            "Confirmar la dirección",
        ),
        "en": (
            "Confirm your new email address",
            "To use this address for your GastroScheduler account, open this link. It works for {minutes} minutes.\n\nIf you did not ask for it, ignore this message.",
            "Confirm the address",
        ),
        "de": (
            "Bestätige deine neue E-Mail-Adresse",
            "Um diese Adresse für dein GastroScheduler-Konto zu verwenden, öffne diesen Link. Er gilt {minutes} Minuten.\n\nWenn du das nicht angefordert hast, ignoriere diese Nachricht.",
            "Adresse bestätigen",
        ),
        "tr": (
            "Yeni e-posta adresinizi onaylayın",
            "Bu adresi GastroScheduler hesabınızda kullanmak için bu bağlantıyı açın. Bağlantı {minutes} dakika geçerlidir.\n\nBunu siz istemediyseniz bu mesajı dikkate almayın.",
            "Adresi onayla",
        ),
        "it": (
            "Conferma il tuo nuovo indirizzo email",
            "Per usare questo indirizzo nel tuo account GastroScheduler, apri questo link. Vale {minutes} minuti.\n\nSe non l'hai chiesto tu, ignora questo messaggio.",
            "Conferma l'indirizzo",
        ),
    },
    "email_changed": {
        "es": (
            "Cambió el email de tu cuenta",
            "La cuenta de GastroScheduler que usaba esta dirección ahora usa otra. Si no fuiste vos, avisale enseguida a quien administra tu empresa.",
            None,
        ),
        "en": (
            "The email of your account has changed",
            "The GastroScheduler account that used this address now uses another one. If it was not you, tell whoever manages your company at once.",
            None,
        ),
        "de": (
            "Die E-Mail-Adresse deines Kontos wurde geändert",
            "Das GastroScheduler-Konto mit dieser Adresse verwendet jetzt eine andere. Wenn du das nicht warst, melde dich sofort bei der Verwaltung deines Betriebs.",
            None,
        ),
        "tr": (
            "Hesabınızın e-posta adresi değişti",
            "Bu adresi kullanan GastroScheduler hesabı artık başka bir adres kullanıyor. Bunu siz yapmadıysanız işletmenizin yöneticisine hemen haber verin.",
            None,
        ),
        "it": (
            "L'email del tuo account è cambiata",
            "L'account GastroScheduler che usava questo indirizzo ora ne usa un altro. Se non l'hai fatto tu, avvisa subito chi gestisce la tua azienda.",
            None,
        ),
    },
    "access_removed": {
        "es": (
            "Ya no tenés acceso a tus turnos",
            "{company} quitó el acceso de esta dirección a GastroScheduler. Si seguís trabajando ahí y no te avisaron, preguntale a tu encargado.",
            None,
        ),
        "en": (
            "You no longer have access to your shifts",
            "{company} removed the access of this address to GastroScheduler. If you still work there and nobody told you, ask your manager.",
            None,
        ),
        "de": (
            "Du hast keinen Zugriff mehr auf deine Schichten",
            "{company} hat den Zugriff dieser Adresse auf GastroScheduler entfernt. Wenn du dort noch arbeitest und nichts davon weißt, frag deine Vorgesetzten.",
            None,
        ),
        "tr": (
            "Artık vardiyalarınıza erişiminiz yok",
            "{company}, bu adresin GastroScheduler erişimini kaldırdı. Hâlâ orada çalışıyorsanız ve size haber verilmediyse yöneticinize sorun.",
            None,
        ),
        "it": (
            "Non hai più accesso ai tuoi turni",
            "{company} ha tolto a questo indirizzo l'accesso a GastroScheduler. Se lavori ancora lì e nessuno ti ha avvisato, chiedi al tuo responsabile.",
            None,
        ),
    },
    "password_changed": {
        "es": (
            "Cambió la contraseña de tu cuenta",
            "La contraseña de tu cuenta de GastroScheduler se cambió y se cerraron todas las sesiones. Si no fuiste vos, pedí una contraseña nueva desde la pantalla de entrada.",
            "Abrir GastroScheduler",
        ),
        "en": (
            "The password of your account has changed",
            "The password of your GastroScheduler account was changed and every session was closed. If it was not you, ask for a new password on the login page.",
            "Open GastroScheduler",
        ),
        "de": (
            "Das Passwort deines Kontos wurde geändert",
            "Das Passwort deines GastroScheduler-Kontos wurde geändert und alle Sitzungen wurden beendet. Wenn du das nicht warst, fordere auf der Anmeldeseite ein neues Passwort an.",
            "GastroScheduler öffnen",
        ),
        "tr": (
            "Hesabınızın şifresi değişti",
            "GastroScheduler hesabınızın şifresi değiştirildi ve tüm oturumlar kapatıldı. Bunu siz yapmadıysanız giriş ekranından yeni bir şifre isteyin.",
            "GastroScheduler'ı aç",
        ),
        "it": (
            "La password del tuo account è cambiata",
            "La password del tuo account GastroScheduler è stata cambiata e tutte le sessioni sono state chiuse. Se non l'hai fatto tu, chiedi una nuova password dalla pagina di accesso.",
            "Apri GastroScheduler",
        ),
    },
    "schedule_published": {
        "es": (
            "Tus turnos del {first} al {last}",
            "Ya están tus turnos de la semana del {first} al {last} en {company}.",
            "Ver mis turnos",
        ),
        "en": (
            "Your shifts from {first} to {last}",
            "Your shifts for the week of {first} to {last} at {company} are ready.",
            "See my shifts",
        ),
        "de": (
            "Deine Schichten vom {first} bis {last}",
            "Deine Schichten für die Woche vom {first} bis {last} bei {company} sind da.",
            "Meine Schichten ansehen",
        ),
        "tr": (
            "{first} - {last} vardiyalarınız",
            "{company} işletmesindeki {first} - {last} haftasına ait vardiyalarınız hazır.",
            "Vardiyalarımı gör",
        ),
        "it": (
            "I tuoi turni dal {first} al {last}",
            "I tuoi turni della settimana dal {first} al {last} da {company} sono pronti.",
            "Vedi i miei turni",
        ),
    },
    "schedule_changed": {
        "es": (
            "Cambiaron tus turnos del {first} al {last}",
            "Hubo cambios en tus turnos de la semana del {first} al {last} en {company}. Días que cambian: {days_changed}.",
            "Ver los cambios",
        ),
        "en": (
            "Your shifts from {first} to {last} have changed",
            "There are changes in your shifts for the week of {first} to {last} at {company}. Days that change: {days_changed}.",
            "See the changes",
        ),
        "de": (
            "Deine Schichten vom {first} bis {last} haben sich geändert",
            "Deine Schichten für die Woche vom {first} bis {last} bei {company} haben sich geändert. Betroffene Tage: {days_changed}.",
            "Änderungen ansehen",
        ),
        "tr": (
            "{first} - {last} vardiyalarınız değişti",
            "{company} işletmesindeki {first} - {last} haftasına ait vardiyalarınızda değişiklik var. Değişen günler: {days_changed}.",
            "Değişiklikleri gör",
        ),
        "it": (
            "I tuoi turni dal {first} al {last} sono cambiati",
            "Ci sono modifiche nei tuoi turni della settimana dal {first} al {last} da {company}. Giorni che cambiano: {days_changed}.",
            "Vedi le modifiche",
        ),
    },
    "request_approved": {
        "es": (
            "Aprobaron tu pedido de días",
            "{company} aprobó tu pedido del {first} al {last}.",
            "Ver mis pedidos",
        ),
        "en": (
            "Your request was approved",
            "{company} approved your request for {first} to {last}.",
            "See my requests",
        ),
        "de": (
            "Dein Antrag wurde genehmigt",
            "{company} hat deinen Antrag vom {first} bis {last} genehmigt.",
            "Meine Anträge ansehen",
        ),
        "tr": (
            "İzin talebiniz onaylandı",
            "{company}, {first} - {last} tarihleri için talebinizi onayladı.",
            "Taleplerimi gör",
        ),
        "it": (
            "La tua richiesta è stata approvata",
            "{company} ha approvato la tua richiesta dal {first} al {last}.",
            "Vedi le mie richieste",
        ),
    },
    "request_rejected": {
        "es": (
            "No aprobaron tu pedido de días",
            "{company} no aprobó tu pedido del {first} al {last}. Entrá para ver la respuesta.",
            "Ver mis pedidos",
        ),
        "en": (
            "Your request was not approved",
            "{company} did not approve your request for {first} to {last}. Open it to see the answer.",
            "See my requests",
        ),
        "de": (
            "Dein Antrag wurde nicht genehmigt",
            "{company} hat deinen Antrag vom {first} bis {last} nicht genehmigt. Die Antwort siehst du in der App.",
            "Meine Anträge ansehen",
        ),
        "tr": (
            "İzin talebiniz onaylanmadı",
            "{company}, {first} - {last} tarihleri için talebinizi onaylamadı. Cevabı uygulamada görebilirsiniz.",
            "Taleplerimi gör",
        ),
        "it": (
            "La tua richiesta non è stata approvata",
            "{company} non ha approvato la tua richiesta dal {first} al {last}. Entra per vedere la risposta.",
            "Vedi le mie richieste",
        ),
    },
    "announcement": {
        "es": (
            "Hay un aviso para el equipo",
            "{company} publicó un aviso para el equipo: {title}",
            "Leer el aviso",
        ),
        "en": (
            "There is a notice for the team",
            "{company} has a notice for the team: {title}",
            "Read the notice",
        ),
        "de": (
            "Es gibt eine Mitteilung für das Team",
            "{company} hat eine Mitteilung für das Team: {title}",
            "Mitteilung lesen",
        ),
        "tr": (
            "Ekip için bir duyuru var",
            "{company} ekip için bir duyuru yayınladı: {title}",
            "Duyuruyu oku",
        ),
        "it": (
            "C'è un avviso per il team",
            "{company} ha pubblicato un avviso per il team: {title}",
            "Leggi l'avviso",
        ),
    },
    "cover_asked": {
        "es": (
            "¿Podés cubrir un turno el {day}?",
            "Hace falta cubrir un turno en {company}: {area}, el {day} de {from_time} a {to_time}. Entrá y contestá si podés ir. Decir que sí todavía no lo confirma: te avisamos.",
            "Contestar",
        ),
        "en": (
            "Can you cover a shift on {day}?",
            "A shift needs to be covered at {company}: {area}, on {day} from {from_time} to {to_time}. Open the app and say whether you can. Saying yes does not confirm it yet: we will let you know.",
            "Answer",
        ),
        "de": (
            "Kannst du am {day} einspringen?",
            "Bei {company} ist eine Schicht zu besetzen: {area}, am {day} von {from_time} bis {to_time}. Öffne die App und sag, ob du kannst. Ein Ja ist noch keine Bestätigung: Du bekommst Bescheid.",
            "Antworten",
        ),
        "tr": (
            "{day} tarihinde bir vardiyayı üstlenebilir misiniz?",
            "{company} işletmesinde bir vardiya için birine ihtiyaç var: {area}, {day}, {from_time} - {to_time}. Uygulamayı açıp gelip gelemeyeceğinizi belirtin. Evet demek henüz onay değildir: size haber verilecek.",
            "Cevapla",
        ),
        "it": (
            "Puoi coprire un turno il {day}?",
            "C'è un turno da coprire da {company}: {area}, il {day} dalle {from_time} alle {to_time}. Entra e rispondi se puoi. Dire di sì non lo conferma ancora: ti avviseremo.",
            "Rispondi",
        ),
    },
    "cover_confirmed": {
        "es": (
            "Confirmado: trabajás el {day}",
            "El turno es tuyo: {area}, el {day} de {from_time} a {to_time} en {company}. ¡Gracias por cubrirlo!",
            "Ver mis turnos",
        ),
        "en": (
            "Confirmed: you work on {day}",
            "The shift is yours: {area}, on {day} from {from_time} to {to_time} at {company}. Thank you for covering it!",
            "See my shifts",
        ),
        "de": (
            "Bestätigt: Du arbeitest am {day}",
            "Die Schicht gehört dir: {area}, am {day} von {from_time} bis {to_time} bei {company}. Danke fürs Einspringen!",
            "Meine Schichten ansehen",
        ),
        "tr": (
            "Onaylandı: {day} tarihinde çalışıyorsunuz",
            "Vardiya sizin: {area}, {day}, {from_time} - {to_time}, {company}. Üstlendiğiniz için teşekkürler!",
            "Vardiyalarımı gör",
        ),
        "it": (
            "Confermato: lavori il {day}",
            "Il turno è tuo: {area}, il {day} dalle {from_time} alle {to_time} da {company}. Grazie per averlo coperto!",
            "Vedi i miei turni",
        ),
    },
    "cover_closed": {
        "es": (
            "Ya no hace falta cubrir el turno del {day}",
            "El turno de {area} del {day} de {from_time} a {to_time} en {company} ya no hace falta cubrirlo. No hace falta que vayas. ¡Gracias igual!",
            None,
        ),
        "en": (
            "The shift on {day} no longer needs to be covered",
            "The {area} shift on {day} from {from_time} to {to_time} at {company} no longer needs to be covered. You do not need to come. Thank you anyway!",
            None,
        ),
        "de": (
            "Die Schicht am {day} muss nicht mehr übernommen werden",
            "Die Schicht {area} am {day} von {from_time} bis {to_time} bei {company} muss nicht mehr übernommen werden. Du musst nicht kommen. Trotzdem danke!",
            None,
        ),
        "tr": (
            "{day} tarihli vardiya için artık birine gerek yok",
            "{company} işletmesindeki {area} vardiyası ({day}, {from_time} - {to_time}) için artık birine gerek yok. Gelmenize gerek yok. Yine de teşekkürler!",
            None,
        ),
        "it": (
            "Il turno del {day} non è più da coprire",
            "Il turno di {area} del {day} dalle {from_time} alle {to_time} da {company} non è più da coprire. Non serve che tu venga. Grazie lo stesso!",
            None,
        ),
    },
    "cover_answered": {
        "es": (
            "{name} puede cubrir el turno del {day}",
            "{name} dijo que puede cubrir {area}, el {day} de {from_time} a {to_time}. Falta que lo confirmes.",
            "Confirmar",
        ),
        "en": (
            "{name} can cover the shift on {day}",
            "{name} can cover {area}, on {day} from {from_time} to {to_time}. You still have to confirm it.",
            "Confirm",
        ),
        "de": (
            "{name} kann am {day} einspringen",
            "{name} kann {area} am {day} von {from_time} bis {to_time} übernehmen. Du musst es noch bestätigen.",
            "Bestätigen",
        ),
        "tr": (
            "{name}, {day} tarihli vardiyayı üstlenebilir",
            "{name}, {area} vardiyasını üstlenebilir: {day}, {from_time} - {to_time}. Sizin onaylamanız gerekiyor.",
            "Onayla",
        ),
        "it": (
            "{name} può coprire il turno del {day}",
            "{name} può coprire {area}, il {day} dalle {from_time} alle {to_time}. Manca la tua conferma.",
            "Conferma",
        ),
    },
    "time_changed": {
        "es": (
            "Corrigieron tus horas del {day}",
            "Tu encargado corrigió las horas que tenés registradas el {day}. Entrá para ver cómo quedaron.",
            "Ver mis horas",
        ),
        "en": (
            "Your hours on {day} were corrected",
            "Your manager corrected the hours you have on {day}. Open the app to see them.",
            "See my hours",
        ),
        "de": (
            "Deine Stunden vom {day} wurden korrigiert",
            "Deine Stunden vom {day} wurden von der Leitung korrigiert. In der App siehst du, wie sie jetzt sind.",
            "Meine Stunden ansehen",
        ),
        "tr": (
            "{day} tarihli saatleriniz düzeltildi",
            "Yöneticiniz {day} tarihindeki kayıtlı saatlerinizi düzeltti. Son halini uygulamada görebilirsiniz.",
            "Saatlerimi gör",
        ),
        "it": (
            "Le tue ore del {day} sono state corrette",
            "Il tuo responsabile ha corretto le ore registrate il {day}. Entra per vedere come sono adesso.",
            "Vedi le mie ore",
        ),
    },
}
