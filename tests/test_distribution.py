import json
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DistributionChecks(unittest.TestCase):
    def test_prompt_sources_match_copyable_ui(self):
        html = (ROOT / 'memoswitch/recover.html').read_text('utf-8')
        line = next(l for l in html.splitlines() if l.startswith('const prompts='))
        prompts = json.loads(line.split('=', 1)[1])
        for name, prompt in zip(['个人上下文导出.md', '三日画像与记忆研究.md'], prompts, strict=True):
            self.assertEqual((ROOT / 'docs' / name).read_text('utf-8').strip(), prompt.strip())
        self.assertIn('## 可以交给新助手', prompts[0])
        self.assertIn('## 留给我核对', prompts[0])

    def test_personal_context_has_markdown_contract(self):
        prompt = (ROOT / 'docs' / '个人上下文导出.md').read_text('utf-8')
        template = prompt.split('```markdown', 1)[1].split('```', 1)[0]
        for key in ['# 我的个人上下文', '[C01]', '适用范围与变更', '暂不迁移']:
            self.assertIn(key, template)
        for i in range(1, 13):
            self.assertIn(f'| {i:02d} ', prompt)

    def test_profile_covers_choices_and_counterevidence(self):
        prompt = (ROOT / 'docs' / '三日画像与记忆研究.md').read_text('utf-8')
        for key in ['底层驱动', '能力与学习', '行为模式', '风险', '优势组合', '反例',
                    '情绪', '潜在问题', 'D&D', 'MBTI', '一句话画像', '三个值得尝试的改变']:
            self.assertIn(key, prompt)

    def test_distribution_keeps_both_grants(self):
        settings = tomllib.loads((ROOT / 'pyproject.toml').read_text('utf-8'))
        self.assertEqual(settings['project']['license']['file'], 'LICENSE')
        self.assertTrue({'LICENSE', 'NOTICE'}.issubset(settings['tool']['setuptools']['license-files']))
        self.assertIn('PolyForm Noncommercial License 1.0.0', (ROOT / 'LICENSE').read_text('utf-8'))
        notice = (ROOT / 'NOTICE').read_text('utf-8')
        for term in ['Required Notice:', 'prompt templates', 'MIT License', 'Conversation to Local']:
            self.assertIn(term, notice)
