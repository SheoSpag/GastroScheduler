"""What the assistant leaves as something to ask, and how the interface is called, in the language of the owner."""

DAYS = {
    "es": ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"),
    "de": ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "tr": ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"),
    "it": ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"),
}
RULES = {
    "es": {"min_shift_minutes": "turno más corto", "max_shift_minutes": "turno más largo", "min_rest_minutes": "descanso entre turnos", "max_week_minutes": "horas por semana antes de avisar", "max_days_per_week": "días por semana", "notice_days": "días de aviso previo"},
    "de": {"min_shift_minutes": "kürzeste Schicht", "max_shift_minutes": "längste Schicht", "min_rest_minutes": "Ruhezeit zwischen Schichten", "max_week_minutes": "Wochenstunden bis zur Warnung", "max_days_per_week": "Tage pro Woche", "notice_days": "Tage Vorlauf"},
    "en": {"min_shift_minutes": "shortest shift", "max_shift_minutes": "longest shift", "min_rest_minutes": "rest between shifts", "max_week_minutes": "weekly hours before a warning", "max_days_per_week": "days per week", "notice_days": "days of notice"},
    "tr": {"min_shift_minutes": "en kısa vardiya", "max_shift_minutes": "en uzun vardiya", "min_rest_minutes": "vardiyalar arası dinlenme", "max_week_minutes": "uyarıdan önceki haftalık saat", "max_days_per_week": "haftalık gün", "notice_days": "önceden haber verme (gün)"},
    "it": {"min_shift_minutes": "turno più corto", "max_shift_minutes": "turno più lungo", "min_rest_minutes": "riposo tra i turni", "max_week_minutes": "ore settimanali prima dell'avviso", "max_days_per_week": "giorni a settimana", "notice_days": "giorni di preavviso"},
}
DOUBTS = {
    "es": {"day": "El horario del {name}: {opens} a {closes}.", "area": "El horario de {name}: {opens} a {closes}.", "existing": "{name} ya está en la sucursal y se cambia desde Áreas.", "repeated": "Ya hay otra área que se llama {name}.", "rule": "La app no permite esta regla: {rules}."},
    "de": {"day": "Öffnungszeit am {name}: {opens} bis {closes}.", "area": "Öffnungszeit von {name}: {opens} bis {closes}.", "existing": "{name} gibt es in der Filiale schon und wird unter Bereiche geändert.", "repeated": "Es gibt schon einen anderen Bereich mit dem Namen {name}.", "rule": "Diese Regel lässt die App nicht zu: {rules}."},
    "en": {"day": "The hours on {name}: {opens} to {closes}.", "area": "The hours of {name}: {opens} to {closes}.", "existing": "{name} is already in the branch and is changed in Areas.", "repeated": "There is already another area called {name}.", "rule": "The app does not allow this rule: {rules}."},
    "tr": {"day": "{name} saatleri: {opens} - {closes}.", "area": "{name} saatleri: {opens} - {closes}.", "existing": "{name} şubede zaten var; Alanlar bölümünden değiştirilir.", "repeated": "{name} adında başka bir alan zaten var.", "rule": "Uygulama bu kurala izin vermiyor: {rules}."},
    "it": {"day": "L'orario di {name}: {opens} - {closes}.", "area": "L'orario di {name}: {opens} - {closes}.", "existing": "{name} esiste già nella sede e si modifica da Aree.", "repeated": "Esiste già un'altra area che si chiama {name}.", "rule": "L'app non permette questa regola: {rules}."},
}
# The same names as in web/assets/js/lang: tests/test_interface.py compares them
SCREENS = {
    "es": {"summary_button": "Ver el resumen", "settings": "Ajustes", "planner": "Planificador", "team": "Equipo", "shifts": "Turnos", "time_clock": "Fichaje", "hours": "Horas"},
    "de": {"summary_button": "Zusammenfassung ansehen", "settings": "Einstellungen", "planner": "Planer", "team": "Team", "shifts": "Schichten", "time_clock": "Zeiterfassung", "hours": "Stunden"},
    "en": {"summary_button": "See the summary", "settings": "Settings", "planner": "Planner", "team": "Team", "shifts": "Shifts", "time_clock": "Time clock", "hours": "Hours"},
    "tr": {"summary_button": "Özeti gör", "settings": "Ayarlar", "planner": "Planlayıcı", "team": "Ekip", "shifts": "Vardiyalar", "time_clock": "Mesai takibi", "hours": "Saatler"},
    "it": {"summary_button": "Vedi il riepilogo", "settings": "Impostazioni", "planner": "Pianificatore", "team": "Team", "shifts": "Turni", "time_clock": "Timbrature", "hours": "Ore"},
}
