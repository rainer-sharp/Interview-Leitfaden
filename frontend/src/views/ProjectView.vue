<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { api } from '../api'
import ProjectAnalysisPanel from '../components/ProjectAnalysisPanel.vue'
import { currentProjectId, loadProjects, setCurrentProject } from '../stores/project'
import { isAdmin } from '../stores/session'
import type { Account, LlmSettings, Project } from '../types'

const props = defineProps<{ id: number }>()
const router = useRouter()

type Field = 'ki_anweisung' | 'ki_analyse_anweisung'

const project = ref<Project | null>(null)
const general = reactive<Record<Field, string>>({ ki_anweisung: '', ki_analyse_anweisung: '' })
const form = reactive({ name: '', beschreibung: '', ki_anweisung: '', ki_analyse_anweisung: '' })
const own = reactive<Record<Field, boolean>>({ ki_anweisung: false, ki_analyse_anweisung: false })
const onlyTranscripts = ref(false)
const accounts = ref<Account[]>([])
const members = ref<number[]>([])
const membersMessage = ref('')
const error = ref('')
const message = ref('')

const INSTRUCTIONS: { field: Field; title: string; help: string }[] = [
  {
    field: 'ki_anweisung',
    title: 'Anweisung für die KI-Bewertung einzelner Interviews',
    help: 'Legt fest, wie das Sprachmodell ein einzelnes Interview zusammenfasst und bewertet.',
  },
  {
    field: 'ki_analyse_anweisung',
    title: 'Anweisung für die KI-Analyse des Projekts',
    help: 'Legt Aufbau und Schwerpunkte der Analyse über alle Interviews fest. Die Kurzzusammenfassung wird daraus abgeleitet.',
  },
]

const value = (field: Field) => (own[field] ? form[field].trim() : '')
const changed = computed(
  () =>
    !!project.value &&
    (form.name !== project.value.name ||
      form.beschreibung !== project.value.beschreibung ||
      INSTRUCTIONS.some(({ field }) => value(field) !== project.value![field])),
)
const exportQuery = computed(() => (onlyTranscripts.value ? '?nur_transkripte=true' : ''))

function fill(values: Project) {
  project.value = values
  Object.assign(form, {
    name: values.name,
    beschreibung: values.beschreibung,
    ki_anweisung: values.ki_anweisung,
    ki_analyse_anweisung: values.ki_analyse_anweisung,
  })
  own.ki_anweisung = !!values.ki_anweisung
  own.ki_analyse_anweisung = !!values.ki_analyse_anweisung
  members.value = values.mitglieder.map((m) => m.id)
}

async function saveMembers() {
  error.value = membersMessage.value = ''
  try {
    fill(await api.put<Project>(`/projekte/${props.id}/mitglieder`, members.value))
    membersMessage.value = 'Gespeichert.'
  } catch (e) {
    error.value = (e as Error).message
  }
}

function toggleOwn(field: Field) {
  // Als Ausgangspunkt die allgemeine Anweisung übernehmen, damit nur noch angepasst werden muss.
  if (own[field] && !form[field].trim()) form[field] = general[field]
}

function open() {
  setCurrentProject(props.id)
  router.push('/')
}

async function save() {
  error.value = message.value = ''
  if (INSTRUCTIONS.some(({ field }) => own[field] && !form[field].trim())) {
    error.value = 'Eine eigene Anweisung ist leer. Text eintragen oder das Häkchen „Eigene Anweisung“ entfernen.'
    return
  }
  try {
    fill(
      await api.put<Project>(`/projekte/${props.id}`, {
        name: form.name,
        beschreibung: form.beschreibung,
        ki_anweisung: value('ki_anweisung'),
        ki_analyse_anweisung: value('ki_analyse_anweisung'),
      }),
    )
    await loadProjects()
    message.value = 'Gespeichert.'
  } catch (e) {
    error.value = (e as Error).message
  }
}

async function loadProject() {
  error.value = message.value = membersMessage.value = ''
  try {
    fill(await api.get<Project>(`/projekte/${props.id}`))
  } catch (e) {
    error.value = (e as Error).message
  }
}

// Projekt oben gewechselt: dieselbe Ansicht bleibt, nur die ID ändert sich
watch(() => props.id, loadProject)

onMounted(async () => {
  await loadProject()
  try {
    const llm = await api.get<LlmSettings>('/einstellungen/llm')
    general.ki_anweisung = llm.anweisung
    general.ki_analyse_anweisung = llm.analyse_anweisung
    if (isAdmin.value) accounts.value = (await api.get<Account[]>('/benutzer')).filter((a) => a.rolle === 'interviewer')
  } catch (e) {
    error.value = (e as Error).message
  }
})
</script>

<template>
  <main class="page max-w-3xl space-y-6">
    <RouterLink to="/projekte" class="link text-sm">← Alle Projekte</RouterLink>
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 class="page-title">{{ project?.name ?? 'Projekt' }}</h1>
        <!-- eine Zeile, sonst zeigt whitespace-pre-line den Umbruch der Vorlage mit an -->
        <p v-if="project?.beschreibung" class="mt-1 whitespace-pre-line" data-testid="project-description">{{ project.beschreibung }}</p>
        <p v-if="project" class="muted">
          {{ project.gruppen }} {{ project.gruppen === 1 ? 'Gruppe' : 'Gruppen' }} · {{ project.interviews }}
          {{ project.interviews === 1 ? 'Interview' : 'Interviews' }}
        </p>
      </div>
      <button v-if="project && project.id !== currentProjectId" class="btn" @click="open">Als aktuelles Projekt öffnen</button>
    </div>
    <p v-if="error" class="error-box" role="alert">{{ error }}</p>

    <template v-if="project">
      <section class="card space-y-3" data-testid="project-export">
        <h2 class="font-semibold">Alle Interviews als eine Datei</h2>
        <p class="muted">
          Fasst alle Interviews des Projekts zusammen: je Interview Fragen mit Notizen, Gesamtnotiz, KI-Bewertung und
          Transkripte. Markdown zum Lesen und Weitergeben, JSON zur Weiterverarbeitung (z. B. in anderen KI-Werkzeugen).
        </p>
        <label class="flex items-center gap-2 text-sm">
          <input v-model="onlyTranscripts" type="checkbox" /> Nur Transkripte
        </label>
        <div class="flex flex-wrap gap-2">
          <a :href="`/api/projekte/${id}/export.md${exportQuery}`" class="btn" download>Markdown</a>
          <a :href="`/api/projekte/${id}/export.json${exportQuery}`" class="btn" download>JSON</a>
        </div>
      </section>

      <ProjectAnalysisPanel :project-id="id" />

      <section class="card space-y-3" data-testid="project-members">
        <h2 class="font-semibold">Zugeordnete Interviewer</h2>
        <p class="muted">
          Sie sehen das Projekt mit allen Interviews und führen eigene Interviews darin. Admins sehen alle Projekte.
        </p>
        <template v-if="isAdmin">
          <p v-if="!accounts.length" class="muted">
            Noch keine Interviewer-Konten. Anlegen unter <RouterLink to="/benutzer" class="link">Benutzer</RouterLink>.
          </p>
          <div v-else class="flex flex-wrap gap-x-4 gap-y-1">
            <label v-for="account in accounts" :key="account.id" class="inline-flex items-center gap-2 text-sm">
              <input v-model="members" type="checkbox" :value="account.id" />
              {{ account.name }}<span v-if="!account.aktiv" class="text-stone-500">(gesperrt)</span>
            </label>
          </div>
          <div v-if="accounts.length" class="flex flex-wrap items-center gap-3">
            <button class="btn" @click="saveMembers">Zuordnung speichern</button>
            <span v-if="membersMessage" class="text-sm text-accent-800" role="status">{{ membersMessage }}</span>
          </div>
        </template>
        <p v-else class="text-sm">
          {{ project.mitglieder.map((m) => m.name).join(', ') || 'keine' }}
        </p>
      </section>

      <form class="card space-y-4" data-testid="project-settings" @submit.prevent="save">
        <h2 class="font-semibold">Projekt bearbeiten</h2>
        <div>
          <label class="label" for="p-name">Name</label>
          <input id="p-name" v-model="form.name" class="input" required maxlength="200" />
        </div>
        <div>
          <label class="label" for="p-desc">Beschreibung</label>
          <textarea id="p-desc" v-model="form.beschreibung" class="input min-h-28 resize-y" rows="4"></textarea>
        </div>

        <div v-for="item in INSTRUCTIONS" :key="item.field" class="space-y-2 border-t border-stone-200 pt-4">
          <h3 class="font-medium">{{ item.title }}</h3>
          <p class="muted">
            {{ item.help }} Ohne eigene Anweisung gilt die allgemeine aus den
            <RouterLink to="/einstellungen" class="link">Einstellungen</RouterLink>.
          </p>
          <label class="flex items-center gap-2 text-sm">
            <input v-model="own[item.field]" type="checkbox" @change="toggleOwn(item.field)" />
            <span>Eigene Anweisung: {{ item.title.replace('Anweisung für die ', '') }}</span>
          </label>
          <template v-if="own[item.field]">
            <label class="label" :for="`p-${item.field}`">Anweisung (System-Prompt)</label>
            <textarea :id="`p-${item.field}`" v-model="form[item.field]" class="input min-h-72 font-mono text-sm"></textarea>
            <button type="button" class="link text-sm" @click="form[item.field] = general[item.field]">
              Allgemeine Anweisung als Vorlage einsetzen
            </button>
          </template>
          <details v-else class="text-sm">
            <summary class="cursor-pointer">Allgemeine Anweisung ansehen</summary>
            <pre class="mt-2 rounded bg-stone-50 p-3 text-xs whitespace-pre-wrap text-stone-700">{{ general[item.field] }}</pre>
          </details>
        </div>

        <div class="flex flex-wrap items-center gap-3">
          <button type="submit" class="btn btn-primary" :disabled="!changed">Speichern</button>
          <span v-if="message" class="text-sm text-accent-800" role="status">{{ message }}</span>
        </div>
      </form>
    </template>
  </main>
</template>
