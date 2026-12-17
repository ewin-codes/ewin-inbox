"""How the fields of a website form are usually called, in the languages of the module.

A name is written here the way ``fields.squeeze`` leaves it: lower case, without spaces, "-", "_" and "[]".
"""

ROLES = {
    "email": (
        "email", "mail", "emailaddress", "mailaddress", "youremail", "useremail", "contactemail", "customeremail",
        "correo", "correoelectronico", "correoelectrónico", "tucorreo", "direcciondecorreo",
        "courriel", "adressemail", "adresseemail", "adressecourriel", "votreemail",
        "emailadresse", "mailadresse", "ihreemail", "ihreemailadresse",
        "seuemail", "enderecodeemail", "endereçodeemail",
        "почта", "элпочта", "электроннаяпочта", "адресэлектроннойпочты", "имейл", "емейл", "вашемейл", "вашemail",
        "пошта", "елпошта", "електроннапошта", "адресаелектронноїпошти",
    ),
    "name": (
        "name", "fullname", "yourname", "username", "contactname", "customername", "clientname",
        "nombre", "nombrecompleto", "tunombre", "nombreyapellidos", "nombreyapellido",
        "nom", "nomcomplet", "votrenom", "nometprénom", "nometprenom",
        "vollständigername", "vollstaendigername", "ihrname",
        "nome", "nomecompleto", "seunome",
        "имя", "вашеимя", "фио", "каквасзовут", "имяифамилия",
        "імя", "ім'я", "ім’я", "вашеімя", "вашеім'я", "вашеім’я", "піб",
    ),
    "first_name": (
        "firstname", "givenname", "fname", "prénom", "prenom", "vorname", "primeironome", "primernombre",
    ),
    "last_name": (
        "lastname", "surname", "familyname", "lname", "apellido", "apellidos", "nomdefamille", "nachname",
        "familienname", "sobrenome", "фамилия", "прізвище",
    ),
    "phone": (
        "phone", "tel", "telephone", "phonenumber", "mobile", "mobilephone", "cell", "cellphone", "yourphone",
        "contactphone", "whatsapp",
        "telefono", "teléfono", "movil", "móvil", "numerodetelefono", "númerodeteléfono", "tutelefono", "tuteléfono",
        "téléphone", "portable", "numérodetéléphone", "numerodetelephone", "votretéléphone",
        "telefon", "telefonnummer", "handy", "handynummer", "rufnummer", "ihretelefonnummer",
        "telefone", "celular", "seutelefone",
        "телефон", "номертелефона", "ваштелефон", "мобильный", "тел",
        "номертелефону", "мобільний",
    ),
    "message": (
        "message", "yourmessage", "text", "comment", "comments", "textarea", "question", "inquiry", "enquiry",
        "description", "details", "body", "note", "notes",
        "mensaje", "tumensaje", "comentario", "comentarios", "consulta", "pregunta",
        "votremessage", "commentaire", "commentaires",
        "nachricht", "ihrenachricht", "kommentar", "bemerkung", "anfrage", "frage", "mitteilung",
        "mensagem", "suamensagem", "comentário", "comentários", "pergunta",
        "сообщение", "вашесообщение", "комментарий", "вопрос", "текст", "текстсообщения",
        "повідомлення", "вашеповідомлення", "коментар", "питання", "запитання",
    ),
    "lang": ("lang", "language", "locale", "idioma", "langue", "sprache", "язык", "мова"),
    "page": ("page", "pageurl", "pageaddress", "referer", "referrer", "sourceurl", "página", "pagina", "seite",
             "страница", "сторінка"),
    "request_id": ("requestid", "tranid"),
}

# What a form sends for itself: nobody has to read it.
SERVICE_NAMES = frozenset((
    "key", "cookies", "formid", "grecaptcharesponse", "hcaptcharesponse", "cfturnstileresponse",
))
