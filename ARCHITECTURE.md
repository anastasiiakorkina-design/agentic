# AI Job Application Agent — Architecture & Scaling Guide

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                    AI Job Application Agent                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────┐   │
│  │ Job Scrapers │───▶│  SQLite DB   │◀───│  Proposal Generator  │   │
│  │              │    │  (jobs,      │    │  (Claude Opus 4.6    │   │
│  │ • Upwork RSS │    │  proposals,  │    │  adaptive thinking)  │   │
│  │ • LinkedIn   │    │  applications│    └──────────────────────┘   │
│  │ • RSS feeds  │    │  ab_variants)│              │                │
│  │ • Playwright │    └──────────────┘              ▼                │
│  │   (Fiverr,   │           │              ┌──────────────────┐     │
│  │    Freelancer│           │              │  CV Tailoring    │     │
│  └──────────────┘           │              │  Engine          │     │
│                             │              │  (docx output)   │     │
│  ┌──────────────────────────▼──────────────────────────────┐  │     │
│  │              Knowledge Base                              │  │     │
│  │  • Profile data (skills, projects, case studies)        │  │     │
│  │  • Sentence-transformers embeddings (local, free)       │  │     │
│  │  • Semantic retrieval: top-k relevant projects per job  │  │     │
│  └─────────────────────────────────────────────────────────┘  │     │
│                             │                                  │     │
│  ┌──────────────────────────▼──────────────────────────────┐  │     │
│  │              Human Review Dashboard (Rich CLI)           │  │     │
│  │  • Stats overview                                        │  │     │
│  │  • Review/approve/edit/reject proposals                  │  │     │
│  │  • A/B variant performance                               │  │     │
│  │  • Application pipeline                                  │  │     │
│  └─────────────────────────────────────────────────────────┘  │     │
│                             │                                  │     │
│  ┌──────────────────────────▼──────────────────────────────┐  │     │
│  │              Auto-Submitter (Playwright)                  │  │     │
│  │  • Upwork: full automation                               │  │     │
│  │  • LinkedIn: semi-automated (opens page)                 │  │     │
│  │  • Others: generates text for manual copy-paste          │  │     │
│  │  • Rate limiting + random delays                         │  │     │
│  │  • Session persistence (no re-login per run)             │  │     │
│  └─────────────────────────────────────────────────────────┘  │     │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

## Proposal Generation Flow

```
Job Description
     │
     ▼
Knowledge Base (semantic search)
     │ ─ top 3 relevant projects
     │ ─ top 1 case study
     │ ─ matching skills
     ▼
Claude Opus 4.6 (adaptive thinking + streaming)
     │ System prompt: rules + tone guidelines
     │ User prompt: job details + profile context + variant instruction
     ▼
Proposal (200-350 words)
     │ ─ Hook (problem/goal first)
     │ ─ Problem understanding
     │ ─ Solution approach
     │ ─ Social proof (specific result)
     │ ─ CTA
     ▼
Human Review → Approve → Submit
```

## Database Schema

```
jobs
  id, platform, external_id, url, title, description
  budget_min, budget_max, budget_type
  client_name, client_rating, client_total_spent
  posted_at, scraped_at, status, relevance_score

proposals
  id, job_id, version, text, hook, tone, ab_variant
  generated_at, tokens_used, model

applications
  id, job_id, proposal_id, status
  submitted_at, bid_amount, response_received, outcome

daily_stats
  date, jobs_scraped, jobs_filtered, proposals_generated
  applications_sent, responses_received, contracts_won
```

## Scaling to 50–100 Applications/Day

### Phase 1 — Manual Review (current, safe)
- Run `python main.py run` once or twice daily
- Review all proposals in dashboard
- Approve 5–10 per session
- Target: 10–20 high-quality apps/day

### Phase 2 — Semi-Automated Review
- Set AUTO_SUBMIT_ENABLED=true for Upwork only
- Keep HUMAN_REVIEW_REQUIRED=true
- Use batch approve in dashboard
- Target: 20–40 apps/day

### Phase 3 — Scheduled Automation
- Cron job: `0 7,12,17 * * * cd /path && python main.py run`
- Slack/Discord notifications for review queue
- Auto-approve if relevance_score >= 0.85 AND client_rating >= 4.7
- Target: 50–100 apps/day (quality maintained by score threshold)

## A/B Testing Strategy

Three variants generated per job (on demand):
- **Variant A**: Standard — leads with pain point, uses specific result number
- **Variant B**: Pattern interrupt — surprising insight/question
- **Variant C**: Social proof first — starts with the relevant past result

Track in `applications` table. Run `python main.py dashboard` → A/B Report.
After 50+ applications, keep the variant with highest reply rate.

## Improving Reply Rate

1. **Faster application**: Apply within 1-2 hours of posting (set up cron)
2. **Score threshold**: Only apply if relevance_score >= 0.65
3. **Budget alignment**: Bid within ±20% of client's stated budget
4. **Hook testing**: Use the A/B system to find what grabs attention
5. **Follow-up system**: If no reply in 5 days, send a brief follow-up
6. **Portfolio links**: Include a direct portfolio URL for relevant category
7. **Questions in proposal**: End with a specific question about their project

## Risk Mitigation

| Risk | Mitigation |
|------|-----------|
| Account ban (Upwork) | Max 10 apps/day, random delays, natural typing simulation |
| Low quality | Minimum relevance score threshold (0.6+), human review required |
| CAPTCHA | Graceful fallback to manual submission |
| Rate limits (Claude API) | Tenacity retry decorator with exponential backoff |
| Data loss | SQLite auto-backup, all proposals stored before submission |
| ToS violations | No mass-messaging, no fake profiles, respect rate limits |

## Environment Variables Quick Reference

```bash
ANTHROPIC_API_KEY=       # Required: Claude API key
UPWORK_USERNAME=         # Optional: for auto-submission
UPWORK_PASSWORD=         # Optional: for auto-submission
AUTO_SUBMIT_ENABLED=false  # Must set true to enable auto-submit
HUMAN_REVIEW_REQUIRED=true  # Recommended: always keep true initially
MAX_DAILY_APPLICATIONS=20  # Safety cap
MIN_BUDGET_USD=300         # Skip low-budget jobs
```
