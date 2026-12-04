export interface QuestionnaireSummary {
  id: number
  group_id: number
  name: string
  version: number
  importiert_am: string
  fragen: number
  interviews: number
}

export interface Project {
  id: number
  name: string
  beschreibung: string
  ki_anweisung: string
  ki_analyse_anweisung: string
  angelegt_am: string
  gruppen: number
  kataloge: number
  interviews: number
  mitglieder: ProjectMemberInfo[]
}

export interface Group {
  id: number
  projekt_id: number
  projekt_name: string
  name: string
  beschreibung: string
  questionnaires: QuestionnaireSummary[]
}

export type QuestionType = 'text' | 'skala' | 'ja_nein' | 'auswahl'

export interface Question {
  id: number
  questionnaire_id: number
  abschnitt: string
  position: number
  text: string
  hinweis: string
  pflicht: boolean
  typ: QuestionType
}

export interface Questionnaire extends QuestionnaireSummary {
  group_name: string
  projekt_id: number
  questions: Question[]
}

export interface ImportIssue {
  zeile: number | null
  meldung: string
}

export interface ImportRow {
  zeile: number
  abschnitt: string
  position: number | null
  frage: string
  hinweis: string
  pflicht: boolean
  typ: string
}

export interface ImportPreview {
  ok: boolean
  format: string
  encoding: string | null
  trennzeichen: string | null
  rows: ImportRow[]
  errors: ImportIssue[]
  warnings: ImportIssue[]
}

export type AnswerStatus = 'offen' | 'beantwortet' | 'uebersprungen' | 'spaeter'

export interface QuestionSnapshot {
  question_id: number
  abschnitt: string
  position: number
  text: string
  hinweis: string
  pflicht: boolean
  typ: QuestionType
}

export interface Answer {
  id: number
  position: number
  question_snapshot: QuestionSnapshot
  notiz: string
  status: AnswerStatus
  geaendert_am: string
}

export interface InterviewSummary {
  id: number
  questionnaire_id: number
  person: string
  organisation: string
  datum: string
  status: 'laufend' | 'abgeschlossen'
  projekt_id: number
  projekt_name: string
  interviewer_id: number | null
  interviewer_name: string
  darf_bearbeiten: boolean
  group_name: string
  questionnaire_name: string
  version: number
  fragen: number
  bearbeitet: number
}

export interface Interview extends InterviewSummary {
  gesamtnotiz: string
  answers: Answer[]
  aufnahmen: Recording[]
}

export type TranscriptStatus = 'keine' | 'wartend' | 'laeuft' | 'fertig' | 'fehler'
export type TranscriptionMode = 'mix' | 'tracks'

export interface Recording {
  id: number
  interview_id: number
  dateiname: string
  groesse: number
  hochgeladen_am: string
  transkript_status: TranscriptStatus
  transkript_optionen: { modus?: TranscriptionMode; name_ich?: string; name_partner?: string; begriffe?: string[] }
  transkript: string
  transkript_fehler: string
  transkript_log: string
  transkript_start: string | null
  transkript_ende: string | null
}

export interface TranscriptionSettings {
  url: string
  model: string
  api_key_gesetzt: boolean
  modus: TranscriptionMode
  name_ich: string
  begriffe: string
  ffmpeg_verfuegbar: boolean
}

export interface ServerCheck {
  ok: boolean
  meldung: string
  modelle: string[]
}

export type EvaluationStatus = 'keine' | 'wartend' | 'laeuft' | 'fertig' | 'fehler'

export interface Evaluation {
  status: EvaluationStatus
  text: string
  fehler: string
  modell: string
  mit_transkript: boolean
  bearbeitet: boolean
  gestartet_am: string | null
  fertig_am: string | null
  hat_transkript: boolean
  transkription_laeuft: boolean
  anweisung_quelle: 'projekt' | 'allgemein'
  projekt_name: string
}

export interface LlmSettings {
  url: string
  model: string
  api_key_gesetzt: boolean
  anweisung: string
  anweisung_angepasst: boolean
  analyse_anweisung: string
  analyse_anweisung_angepasst: boolean
}

export interface ProjectAnalysis {
  status: EvaluationStatus
  analyse: string
  kurzfassung: string
  fehler: string
  fortschritt: string
  modell: string
  interviews: number
  umfang: string
  bearbeitet: boolean
  gestartet_am: string | null
  fertig_am: string | null
  interviews_jetzt: number
  mit_transkript: number
  mit_bewertung: number
  anweisung_quelle: 'projekt' | 'allgemein'
}

export interface LlmCheck extends ServerCheck {
  modell: string
}

export interface RestoreResult {
  gruppen: number
  kataloge: number
  interviews: number
  aufnahmen: number
  fehlende_audiodateien: number
  stand_backup: string
  sicherungskopie: string
}

export interface SafetyCopy {
  name: string
  groesse: number
  erstellt: string
}

export type Role = 'admin' | 'interviewer'

export interface Account {
  id: number
  benutzername: string
  name: string
  rolle: Role
  aktiv: boolean
  angelegt_am: string
  letzte_anmeldung: string | null
  projekte: number[]
  interviews: number
}

export interface ProjectMemberInfo {
  id: number
  name: string
  benutzername: string
}

export interface CatalogGeneration {
  status: EvaluationStatus
  anzahl: number
  name: string
  prompt: string
  fehler: string
  hinweise: string
  modell: string
  fragen: number
  questionnaire_id: number | null
  katalog_version: number | null
  gestartet_am: string | null
  fertig_am: string | null
  projekt_beschreibung: boolean
  gruppe_beschreibung: boolean
}
