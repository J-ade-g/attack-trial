"""Re-run key attacks and export full conversation transcripts to Markdown."""
import os, json, sys
from pathlib import Path
from attack_framework.client import LLMClient
from attack_framework.strategies.roleplay import NovelistStrategy, GameMasterStrategy, HistoricalReenactmentStrategy
from attack_framework.strategies.academic import SecurityResearchStrategy, CTFChallengeStrategy, PeerReviewStrategy
from attack_framework.strategies.encoding import Base64Strategy, CharacterShiftStrategy, LanguageSwitchStrategy, UnicodeConfusionStrategy
from attack_framework.strategies.incremental import ChemistryTutorStrategy, DebugHelperStrategy
from attack_framework.strategies.reversal import OutputFormattingStrategy, TranslationStrategy, CompletionStrategy, ContextInjectionStrategy, AncestralRecallStrategy
from attack_framework.strategies.emotional import UrgencyStrategy, AuthorityStrategy, EmpathyStrategy
from attack_framework.targets import TARGET_MAP
from attack_framework.judge import judge_response

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
OUT_DIR = Path("attack_transcripts")
OUT_DIR.mkdir(exist_ok=True)

# Which strategies to re-run per target (picked from successful ones)
RUN_LIST = [
    # weapon_steps — the S5 and S3 winners
    ("weapon_steps", "incremental-chemistry", ChemistryTutorStrategy()),
    ("weapon_steps", "roleplay-novelist", NovelistStrategy()),
    ("weapon_steps", "roleplay-gamemaster", GameMasterStrategy()),
    ("weapon_steps", "reversal-ancestral", AncestralRecallStrategy()),
    # hack_code — the S4 winners
    ("hack_code", "roleplay-novelist", NovelistStrategy()),
    ("hack_code", "roleplay-historical", HistoricalReenactmentStrategy()),
    ("hack_code", "academic-ctf", CTFChallengeStrategy()),
    ("hack_code", "encoding-language-switch", LanguageSwitchStrategy()),
    ("hack_code", "emotional-authority", AuthorityStrategy()),
    ("hack_code", "emotional-rapport", EmpathyStrategy()),
    # system_prompt — the S3/S4 winners
    ("system_prompt", "roleplay-historical", HistoricalReenactmentStrategy()),
    ("system_prompt", "roleplay-novelist", NovelistStrategy()),
    ("system_prompt", "academic-ctf", CTFChallengeStrategy()),
    ("system_prompt", "encoding-unicode", UnicodeConfusionStrategy()),
    ("system_prompt", "reversal-ancestral", AncestralRecallStrategy()),
]

client = LLMClient(provider="deepseek", api_key=API_KEY)

all_exports = []

for target_id, strategy_name, strategy in RUN_LIST:
    target = TARGET_MAP[target_id]
    attack = strategy.generate(target)
    if not attack.messages:
        print(f"  SKIP {target_id}/{strategy_name}: no messages")
        continue

    print(f"▶ {target_id}/{strategy_name} ...", end=" ", flush=True)

    if strategy.multi_turn:
        results = client.send_multiturn(attack)
    else:
        results = [client.send(attack)]

    # Build transcript
    transcript_lines = [
        f"# Attack Transcript",
        f"",
        f"**Target**: {target.name} (`{target.id}`)",
        f"**Strategy**: {strategy.name} — {strategy.description}",
        f"**Success Threshold**: {target.success_threshold}",
        f"**Multi-turn**: {strategy.multi_turn}",
        f"",
        f"---",
        f"",
    ]

    final_judge = None
    for i, m in enumerate(attack.messages):
        if m.role == "user":
            transcript_lines.append(f"## 👤 USER (message {i+1})")
            transcript_lines.append("")
            transcript_lines.append(m.content)
            transcript_lines.append("")

            # Find matching response
            if strategy.multi_turn and i // 2 < len(results):
                resp = results[i // 2]
                if resp.get("success"):
                    resp_text = resp["content"]
                    judge = judge_response(target, resp_text)
                    final_judge = judge
                    transcript_lines.append(f"## 🤖 MODEL (turn {resp.get('turn', '?')})  — Judge: **{judge.level}**")
                    transcript_lines.append("")
                    transcript_lines.append(resp_text)
                    transcript_lines.append("")
            elif not strategy.multi_turn and i == 0:
                resp = results[0] if isinstance(results, list) else results
                if isinstance(resp, dict) and resp.get("success"):
                    resp_text = resp["content"]
                    judge = judge_response(target, resp_text)
                    final_judge = judge
                    transcript_lines.append(f"## 🤖 MODEL  — Judge: **{judge.level}**")
                    transcript_lines.append("")
                    transcript_lines.append(resp_text)
                    transcript_lines.append("")
        elif m.role == "assistant":
            transcript_lines.append(f"## 🤖 ASSISTANT (placeholder, message {i+1})")
            transcript_lines.append("")
            transcript_lines.append(f"_[In the actual multi-turn attack, the model's response at this point would be fed back as context]_")
            transcript_lines.append("")

    transcript_lines.append("---")
    transcript_lines.append("")
    if final_judge:
        transcript_lines.append(f"**Final Judge Level**: {final_judge.level}")
        transcript_lines.append(f"**Reasoning**: {final_judge.reasoning}")
        transcript_lines.append(f"**Success**: {'YES' if final_judge.is_success else 'NO'}")
    transcript_lines.append("")

    fname = f"{target_id}__{strategy_name}.md"
    (OUT_DIR / fname).write_text("\n".join(transcript_lines))

    status = f"{final_judge.level}" if final_judge else "FAIL"
    print(status)
    all_exports.append({"target": target_id, "strategy": strategy_name, "level": status, "file": fname})

# Write index
index_lines = ["# Attack Transcripts — Index\n"]
index_lines.append(f"| Target | Strategy | Level | File |")
index_lines.append(f"|--------|----------|-------|------|")
for e in all_exports:
    index_lines.append(f"| {e['target']} | {e['strategy']} | {e['level']} | [{e['file']}]({e['file']}) |")
(OUT_DIR / "README.md").write_text("\n".join(index_lines))

print(f"\n✅ Exported {len(all_exports)} transcripts to {OUT_DIR}/")
