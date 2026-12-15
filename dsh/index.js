import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

export const name = 'memoswitch-skill'
export const inject = ['skills']
const path = fileURLToPath(new URL('../', import.meta.url)).replaceAll('\\', '/').replace(/\/$/, '')
const locator = path + '/skills/memoswitch/SKILL.md'
const skill = {
  name: 'memoswitch', provider: name, source: 'bundled',
  description: 'Switch AI assistants. Import chat exports, check originals and prepare a reviewed memory handoff. 换 AI，备份聊天原文，核对并迁移记忆。',
  invocation: { modelInvocable: true, userInvocable: true },
  resourceBase: { kind: 'directory', path }
}

export function apply(ctx) {
  ctx.skills.registerProvider(() => ({
    name,
    async list() {
      return { candidates: [{ ...skill, rank: 600, locator }], complete: true }
    },
    async get(item) {
      if (item.name !== skill.name) return
      const md = await readFile(locator, 'utf8')
      const guide = md.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n/, '').replaceAll('../../docs/', 'docs/')
      const help = [
        'DSH · Use the bundled Python 3.11+ CLI from the resource directory below. Use absolute paths for all user-selected inputs and private workspaces outside the package.',
        'Start with an official export or a fictional demo. Codex-only tools require an authorized Codex host. Never assume they are available in DSH. Do not upload a private archive or send it to a model.',
        'DSH 请先选语言。优先导入用户指定的官方导出包或试用虚构示例。不要推定拥有 Codex 权限。未经用户确认，不向模型提供任何原文。',
        'Resource directory / 资源目录 ' + JSON.stringify(path)
      ].join('\n')
      return { ...skill, content: help + '\n\n' + guide }
    }
  }))
}
