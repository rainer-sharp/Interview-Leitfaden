<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../api'
import { evaluationBusy } from '../stores/evaluation'
import { elapsed } from '../stores/recordings'
import type { CatalogGeneration } from '../types'

/** Fragenkatalog für eine Gruppe mit KI erstellen; die Fragen werden danach automatisch als Katalog importiert. */
const props = defineProps<{ groupId: number; projectId: number; context: string }>()
const emit = defineEmits<{ created: [] }>()

const STATUS_LABEL: Record<CatalogGeneration['status'], string> = {
  keine: '',
  wartend: 'wartet auf den LLM-Server',
  laeuft: 'Fragen werden erstellt …',
  fertig: 'erstellt und importiert',
  fehler: 'Fehler',
}
const MIN = 1
const MAX = 100

const job = ref<CatalogGeneration | null>(null)
const anzahl = ref(15)
const name = ref('KI-Entwurf')
const prompt = ref('')
const promptEdited = ref(false)
const error = ref('')
const now = ref(Date.now())

const base = computed(() => `/groups/${props.groupId}/ki-katalog`)
const busy = computed(() => evaluationBusy(job.value))
const countValid = computed(() => Number.isInteger(anzahl.value) && anzahl.value >= MIN && anzahl.value <= MAX)
const missing = computed(() => {
  if (!job.value) return ''
  const parts = [!job.value.projekt_beschreibung && 'das Projekt', !job.value.gruppe_beschreibung && 'die Gruppe']
  return parts.filter(Boolean).join(' und ')
})
const notes = computed(() => (job.value?.hinweise ? job.value.hinweise.split('\n') : []))

let timer: ReturnType<typeof setInterval> | undefined

async function call(action: () => Promise<void>) {
  error.value = ''
  try {
    await action()
  } catch (e) {
    error.value = (e as Error).message
  }
}

const refresh = () =>
  call(async () => {
    const wasBusy = busy.value
    job.value = await api.get<CatalogGeneration>(base.value)
    if (wasBusy && job.value.status === 'fertig') emit('created')
  })

// Nur Antworten auf die letzte Anfrage übernehmen (Anzahl wird beim Tippen mehrfach geändert)
let promptRequest = 0
async function loadPrompt() {
  if (promptEdited.value || !countValid.value) return
  const mine = ++promptRequest
  await call(async () => {
    const result = await api.get<{ prompt: string }>(`${base.value}/prompt?anzahl=${anzahl.value}`)
    if (mine === promptRequest && !promptEdited.value) prompt.value = result.prompt
  })
}

function resetPrompt() {
  promptEdited.value = false
  void loadPrompt()
}

const start = () =>
  call(async () => {
    job.value = await api.post<CatalogGeneration>(base.value, {
      anzahl: anzahl.value,
      name: name.value,
      prompt: promptEdited.value ? prompt.value : '',
    })
  })

const discard = () =>
  call(async () => {
    await api.delete(base.value)
    job.value = await api.get<CatalogGeneration>(base.value)
  })

watch(
  busy,
  (running) => {
    clearInterval(timer)
    if (running)
      timer = setInterval(() => {
        now.value = Date.now()
        void refresh()
      }, 3000)
  },
  { immediate: true },
)
watch(anzahl, loadPrompt)
// Beschreibung der Gruppe geändert oder Gruppe in ein anderes Projekt verschoben: Prompt und Hinweise neu
watch(
  () => [props.context, props.projectId],
  () => {
    void loadPrompt()
    void refresh()
  },
)
onMounted(() => {
  void refresh()
  void loadPrompt()
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <section class="card space-y-3" data-testid="catalog-generation">
    <h2 class="font-semibold">Fragenkatalog mit KI erstellen</h2>
    <p class="muted">
      Das Sprachmodell aus den Einstellungen (dasselbe wie für die Auswertungen) entwirft aus der Beschreibung des
      Projekts und dieser Gruppe einen Leitfaden. Die Fragen werden danach automatisch als Katalog importiert; gibt es
      den Namen schon, als neue Version. Bestehende Kataloge bleiben unverändert. Das Ergebnis ist ein Vorschlag: bitte
      im Katalog prüfen und anpassen.
    </p>
    <p v-if="missing" class="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-950" data-testid="generation-missing">
      Für {{ missing }} ist keine Beschreibung hinterlegt. Je genauer Ziele, Themen und Zielgruppe beschrieben sind,
      desto passender werden die Fragen.
      <RouterLink v-if="!job?.projekt_beschreibung" :to="`/projekte/${projectId}`" class="link">
        Projekt bearbeiten
      </RouterLink>
    </p>
    <p v-if="error" class="error-box" role="alert">{{ error }}</p>

    <div v-if="job && job.status !== 'keine'" class="space-y-2 rounded-md bg-stone-50 p-3 text-sm">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span class="font-medium" data-testid="generation-status">
            „{{ job.name }}“: {{ STATUS_LABEL[job.status] }}
          </span>
          <template v-if="busy && job.gestartet_am"> · {{ elapsed(job.gestartet_am, null, now) }}</template>
          <template v-if="job.status === 'fertig'">
            · {{ job.fragen }} Fragen<template v-if="job.katalog_version"> · Version {{ job.katalog_version }}</template
            ><template v-if="job.modell"> · {{ job.modell }}</template>
          </template>
        </div>
        <div class="flex flex-wrap gap-2">
          <RouterLink
            v-if="job.status === 'fertig' && job.questionnaire_id"
            :to="`/kataloge/${job.questionnaire_id}`"
            class="btn btn-primary"
          >
            Katalog öffnen
          </RouterLink>
          <button class="btn" :class="{ 'btn-danger': busy }" @click="discard">
            {{ busy ? 'Abbrechen' : 'Ausblenden' }}
          </button>
        </div>
      </div>
      <p v-if="job.status === 'fertig' && !job.questionnaire_id" class="muted">
        Der erstellte Katalog wurde inzwischen gelöscht.
      </p>
      <p v-if="job.fehler" class="error-box">{{ job.fehler }}</p>
      <ul v-if="notes.length" class="list-disc pl-5 text-stone-700">
        <li v-for="note in notes" :key="note">{{ note }}</li>
      </ul>
      <p v-if="busy" class="muted">
        Das kann einige Minuten dauern. Die Seite darf geschlossen werden, der Auftrag läuft auf dem Server weiter.
        „Abbrechen“ verwirft nur das Ergebnis; die Anfrage an den LLM-Server läuft zu Ende.
      </p>
    </div>

    <form v-if="!busy" class="space-y-3" @submit.prevent="start">
      <div class="grid gap-3 sm:grid-cols-[10rem_1fr]">
        <div>
          <label class="label" for="gen-count">Anzahl Fragen</label>
          <input id="gen-count" v-model.number="anzahl" type="number" :min="MIN" :max="MAX" class="input" required />
        </div>
        <div>
          <label class="label" for="gen-name">Name des Katalogs</label>
          <input id="gen-name" v-model="name" class="input" required maxlength="200" />
        </div>
      </div>
      <details class="text-sm">
        <summary class="cursor-pointer">Prompt ansehen und anpassen</summary>
        <div class="mt-2 space-y-2">
          <p class="muted">
            Automatisch erstellt aus Projekt- und Gruppenbeschreibung, gewünschter Anzahl und dem Importformat. Wer ihn
            ändert, sollte den Abschnitt „Ausgabeformat“ stehen lassen, sonst lässt sich die Antwort nicht importieren.
          </p>
          <textarea
            id="gen-prompt"
            v-model="prompt"
            class="input min-h-72 resize-y font-mono text-xs"
            aria-label="Prompt für die KI"
            @input="promptEdited = true"
          ></textarea>
          <button v-if="promptEdited" type="button" class="link" @click="resetPrompt">
            Automatisch erstellten Prompt wiederherstellen
          </button>
        </div>
      </details>
      <button class="btn btn-primary" :disabled="!countValid || !name.trim()">Fragen erstellen</button>
    </form>
  </section>
</template>
