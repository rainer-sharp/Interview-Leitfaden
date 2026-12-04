<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../api'
import { currentProject, currentProjectId, ensureProject } from '../stores/project'
import type { Group } from '../types'

const groups = ref<Group[]>([])
const loaded = ref(false)
const name = ref('')
const beschreibung = ref('')
const error = ref('')

// Nur die Antwort auf die letzte Anfrage zählt, sonst überschreibt bei schnellem Projektwechsel eine ältere
let request = 0

async function load() {
  const mine = ++request
  try {
    const projectId = await ensureProject()
    const list = await api.get<Group[]>(`/groups?projekt_id=${projectId}`)
    if (mine !== request) return
    groups.value = list
    loaded.value = true
  } catch (e) {
    error.value = (e as Error).message
  }
}

async function create() {
  error.value = ''
  try {
    await api.post('/groups', { name: name.value, beschreibung: beschreibung.value, projekt_id: currentProjectId.value })
    name.value = ''
    beschreibung.value = ''
    await load()
  } catch (e) {
    error.value = (e as Error).message
  }
}

onMounted(load)
watch(currentProjectId, load)
</script>

<template>
  <main class="page space-y-6">
    <div>
      <h1 class="page-title">Personengruppen</h1>
      <p v-if="currentProject" class="muted" data-testid="current-project">
        Projekt: <RouterLink :to="`/projekte/${currentProject.id}`" class="link">{{ currentProject.name }}</RouterLink>
      </p>
    </div>
    <p v-if="error" class="error-box" role="alert">{{ error }}</p>

    <ul v-if="groups.length" class="grid gap-3 sm:grid-cols-2">
      <li v-for="group in groups" :key="group.id">
        <RouterLink :to="`/gruppen/${group.id}`" class="card block hover:border-accent-600">
          <span class="block font-medium">{{ group.name }}</span>
          <span v-if="group.beschreibung" class="muted block whitespace-pre-line">{{ group.beschreibung }}</span>
          <span class="muted mt-1 block">
            {{ group.questionnaires.length }}
            {{ group.questionnaires.length === 1 ? 'Katalog' : 'Kataloge' }}
          </span>
        </RouterLink>
      </li>
    </ul>
    <p v-else-if="loaded" class="muted">Noch keine Gruppen in diesem Projekt. Legen Sie unten die erste an.</p>

    <form class="card grid gap-3" @submit.prevent="create">
      <div>
        <label class="label" for="group-name">Neue Gruppe</label>
        <input id="group-name" v-model="name" class="input" required placeholder="z. B. Lagerpersonal" />
      </div>
      <div>
        <label class="label" for="group-desc">Beschreibung (optional)</label>
        <textarea id="group-desc" v-model="beschreibung" class="input min-h-24 resize-y" rows="3"></textarea>
      </div>
      <button class="btn btn-primary justify-self-start">Anlegen</button>
    </form>
  </main>
</template>
