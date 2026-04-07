"""
Your professional profile, skills, and project portfolio.

INSTRUCTIONS: Edit every section below with YOUR real data.
The richer this file is, the better Claude can personalise each proposal.
"""
from __future__ import annotations

from dataclasses import dataclass, field


# ── Personal info ────────────────────────────────────────────────────────────

FREELANCER_NAME = "Alex Johnson"
HEADLINE = "Website Developer & AI Automation Specialist"
TAGLINE = (
    "I build high-converting websites and automate business workflows with AI — "
    "helping SMBs get more leads, save time, and scale without hiring."
)
YEARS_EXPERIENCE = 5
LOCATION = "Remote (Global)"
RESPONSE_TIME = "< 2 hours"

# ── Skills ────────────────────────────────────────────────────────────────────

SKILLS: dict[str, list[str]] = {
    "Website Development": [
        "WordPress", "Elementor", "Webflow", "Framer",
        "Shopify", "WooCommerce", "HTML/CSS", "JavaScript",
        "Landing Page Design", "Sales Funnel Pages",
        "Mobile-Responsive Design", "Page Speed Optimisation",
        "Conversion Rate Optimisation (CRO)",
    ],
    "AI & Automation": [
        "Make.com (Integromat)", "Zapier", "n8n",
        "OpenAI API", "Anthropic Claude API",
        "AI Chatbots", "GPT-4 fine-tuning",
        "Voiceflow", "Botpress", "Manychat",
        "Lead Generation Automation",
        "Email Marketing Automation",
        "Customer Support Automation",
        "CRM Automation (HubSpot, GoHighLevel, Notion)",
    ],
    "Integrations": [
        "REST APIs", "Webhooks", "Airtable", "Google Sheets",
        "Notion", "Stripe", "Calendly", "Typeform",
        "ActiveCampaign", "Mailchimp",
    ],
    "Tools": [
        "Figma", "VS Code", "Git", "Cloudflare",
        "Google Analytics", "Google Tag Manager", "Hotjar",
    ],
}

# ── USPs (unique selling points) ─────────────────────────────────────────────

UNIQUE_SELLING_POINTS: list[str] = [
    "Combine web design + AI automation — two services most freelancers only offer separately",
    "Focus exclusively on SMBs: understand their constraints (budget, time, no tech team)",
    "Deliver working systems, not just designs — every project includes training & docs",
    "Fast turnaround: most websites live within 5–7 business days",
    "Results-first mindset: proposals include measurable success metrics",
    "Clear communication: daily updates, zero jargon, Loom video walkthroughs",
]

# ── Portfolio projects ────────────────────────────────────────────────────────

@dataclass
class Project:
    title: str
    category: str          # used for semantic matching
    tags: list[str]        # keywords for retrieval
    description: str
    results: str           # quantified outcome
    tech_stack: list[str]
    client_industry: str
    testimonial: str = ""
    url: str = ""


PROJECTS: list[Project] = [
    Project(
        title="Plumbing Company Website + Lead Gen Automation",
        category="website + automation",
        tags=["wordpress", "lead generation", "local business", "automation", "plumbing", "service business"],
        description=(
            "Redesigned a dated 5-page WordPress site for a local plumbing company. "
            "Added a conversion-optimised homepage with a booking widget, live chat via Tidio, "
            "and a Make.com automation that routes inbound leads to the owner's WhatsApp and CRM "
            "within 60 seconds of form submission."
        ),
        results="Lead response time cut from 8 hours → 60 seconds. Monthly quote requests up 140%.",
        tech_stack=["WordPress", "Elementor Pro", "Make.com", "Tidio", "GoHighLevel"],
        client_industry="Home Services",
        testimonial=(
            "Alex completely transformed how we get leads. We went from missing calls to "
            "responding in under a minute — our close rate jumped significantly."
        ),
    ),
    Project(
        title="E-Commerce Store + Abandoned Cart AI Sequence",
        category="ecommerce + ai automation",
        tags=["shopify", "ecommerce", "abandoned cart", "ai", "email automation", "woocommerce"],
        description=(
            "Built a Shopify store for a health supplement brand with custom product pages, "
            "upsell funnels, and an AI-written abandoned-cart email sequence that personalises "
            "copy per product category using Claude API + Klaviyo."
        ),
        results="Abandoned cart recovery rate improved from 4% → 18%. Store launched in 6 days.",
        tech_stack=["Shopify", "Klaviyo", "Claude API", "Make.com", "Figma"],
        client_industry="Health & Wellness",
        testimonial="The personalised emails feel hand-written. Our recovery revenue alone pays for the project monthly.",
    ),
    Project(
        title="SaaS Landing Page with A/B Testing Setup",
        category="landing page",
        tags=["landing page", "saas", "conversion", "webflow", "ab testing", "startup"],
        description=(
            "Designed and built a high-converting SaaS landing page in Webflow for a B2B "
            "project management tool. Included hero section, feature blocks, pricing table, "
            "social proof, and a demo booking flow. Set up Google Optimize A/B testing for "
            "headline variants."
        ),
        results="Demo booking conversion rate: 6.8% (industry average: 2–3%). Page score: 98/100 PageSpeed.",
        tech_stack=["Webflow", "Google Optimize", "Hotjar", "Calendly", "Zapier"],
        client_industry="B2B SaaS",
        testimonial="Best landing page we've ever had. Demos booked went from 3/week to 20/week.",
    ),
    Project(
        title="AI Customer Support Chatbot for Online Retailer",
        category="ai chatbot + automation",
        tags=["chatbot", "customer support", "ai", "retail", "automation", "voiceflow", "openai"],
        description=(
            "Built a Voiceflow chatbot trained on the client's 200-page FAQ and product catalogue. "
            "Integrated with Shopify for real-time order status lookup. Handles 85% of support "
            "tickets autonomously; escalates to human via Intercom for complex issues."
        ),
        results="Support ticket volume reduced by 68%. CSAT score maintained at 4.7/5.",
        tech_stack=["Voiceflow", "OpenAI GPT-4", "Shopify API", "Intercom", "Make.com"],
        client_industry="E-Commerce / Retail",
        testimonial="Saved us one full-time support hire. The bot handles nights and weekends flawlessly.",
    ),
    Project(
        title="Real Estate Agency Website + AI Lead Qualifier",
        category="website + ai automation",
        tags=["real estate", "website", "ai", "lead qualification", "wordpress", "crm"],
        description=(
            "Built a premium Webflow site for a boutique real estate agency with property "
            "search, virtual tour embeds, and agent profiles. Added an AI lead qualification "
            "chatbot that scores inbound leads (hot/warm/cold) and auto-books viewings into "
            "agent calendars via Calendly + n8n."
        ),
        results="Agent time on unqualified leads reduced by 60%. Viewing bookings up 3×.",
        tech_stack=["Webflow", "n8n", "Claude API", "Calendly", "HubSpot", "Airtable"],
        client_industry="Real Estate",
        testimonial="Our agents now only talk to people ready to buy. Game changer.",
    ),
    Project(
        title="B2B SaaS Onboarding Automation",
        category="workflow automation",
        tags=["saas", "onboarding", "automation", "make.com", "zapier", "b2b", "workflow"],
        description=(
            "Automated the entire new-user onboarding sequence for a B2B analytics SaaS: "
            "welcome email series, in-app checklist triggers, Slack alerts for the CS team, "
            "and a 14-day drip personalised to user role (admin / viewer / developer)."
        ),
        results="Onboarding completion rate up from 34% → 71%. Churn in first 30 days reduced by 40%.",
        tech_stack=["Make.com", "Intercom", "HubSpot", "Slack API", "Airtable"],
        client_industry="B2B SaaS",
        testimonial="This automation paid for itself in the first week by cutting churn.",
    ),
    Project(
        title="Restaurant Website + Online Ordering Funnel",
        category="website",
        tags=["restaurant", "website", "wordpress", "local business", "online ordering"],
        description=(
            "Redesigned a restaurant's outdated site with a full online ordering integration "
            "(Square), automated review-request texts post-visit, and an Instagram-feed "
            "section that updates automatically. Mobile-first design."
        ),
        results="Online orders up 220% in 60 days. Google rating improved from 3.9 → 4.7 (more reviews).",
        tech_stack=["WordPress", "Elementor", "Square", "Twilio", "Make.com"],
        client_industry="Food & Beverage",
        testimonial="We didn't know our website was killing our business. Alex fixed that.",
    ),
    Project(
        title="Agency White-Label Automation Suite",
        category="workflow automation",
        tags=["agency", "white-label", "automation", "reporting", "make.com", "zapier"],
        description=(
            "Built a reusable Make.com automation suite for a digital marketing agency: "
            "auto-generates weekly client reports from Google Analytics + Search Console, "
            "sends branded PDFs via email, and pings the team on Slack if any metric drops "
            "below threshold."
        ),
        results="Reporting time cut from 6 hours/week → 20 minutes. Agency scaled from 8 → 22 clients.",
        tech_stack=["Make.com", "Google Analytics API", "Google Sheets", "Slack", "SendGrid"],
        client_industry="Digital Marketing Agency",
        testimonial="We added 14 new clients because we finally had time to sell.",
    ),
]

# ── Case studies (longer narratives for high-value proposals) ─────────────────

@dataclass
class CaseStudy:
    title: str
    tags: list[str]
    challenge: str
    solution: str
    results: str
    learnings: str


CASE_STUDIES: list[CaseStudy] = [
    CaseStudy(
        title="From 8-Hour Response Times to 60 Seconds: Plumbing Co Lead System",
        tags=["lead generation", "local business", "automation", "website"],
        challenge=(
            "A 12-person plumbing company was losing jobs to competitors because inbound web "
            "leads sat in an email inbox for hours. Owner was too busy on the tools to check "
            "email constantly. Competitors were calling leads within minutes."
        ),
        solution=(
            "Rebuilt the website with a conversion-focused homepage (clear CTA, trust badges, "
            "emergency contact section). Built a Make.com workflow: form submission → immediate "
            "WhatsApp to owner + team → auto-reply SMS to prospect → CRM entry. "
            "Added Tidio chat for instant quoting questions."
        ),
        results=(
            "Response time: 8 hours → 60 seconds. Quote requests: +140% MoM. "
            "Close rate: estimated +25% from faster response. "
            "ROI: project cost recovered in 6 weeks."
        ),
        learnings=(
            "For local service businesses, speed-to-lead is the #1 conversion lever. "
            "Even a basic website redesign plus smart automation beats a beautiful site "
            "with a slow follow-up process."
        ),
    ),
    CaseStudy(
        title="68% Fewer Support Tickets: AI Chatbot for E-Commerce",
        tags=["chatbot", "customer support", "ai", "ecommerce"],
        challenge=(
            "An online retailer with 4,000 monthly orders was drowning in repetitive support "
            "tickets (order status, returns, sizing questions). Two part-time agents couldn't "
            "keep up. CSAT was dropping due to slow responses."
        ),
        solution=(
            "Trained a Voiceflow bot on their FAQ, returns policy, and product catalogue. "
            "Connected it to the Shopify API for live order lookups. Built an escalation path "
            "to Intercom with full conversation context handed off. The bot handles 24/7; "
            "humans handle exceptions and high-value customers."
        ),
        results=(
            "Ticket deflection: 68% of issues resolved by bot. "
            "Agent workload: 2 agents now handle volume of 3. "
            "CSAT: maintained at 4.7/5 despite 40% order growth. "
            "Saved ~$2,800/month in support costs."
        ),
        learnings=(
            "A chatbot must know when to hand off. Customers accept bots for simple tasks; "
            "they need humans for anything emotional or complex. "
            "The escalation design is as important as the bot itself."
        ),
    ),
]

# ── CV template (used for dynamic tailoring) ──────────────────────────────────

CV_SUMMARY_TEMPLATE = """\
{name} | {headline}

{tagline}

SKILLS
{skills_list}

SELECTED PROJECTS
{projects_list}

WHY WORK WITH ME
{unique_points}

Let's talk about your project.
"""

# ── Hourly/project rates ──────────────────────────────────────────────────────

RATES = {
    "website_simple": {"min": 800, "max": 2500, "currency": "USD"},
    "website_advanced": {"min": 2500, "max": 6000, "currency": "USD"},
    "automation_simple": {"min": 500, "max": 1500, "currency": "USD"},
    "automation_complex": {"min": 1500, "max": 5000, "currency": "USD"},
    "chatbot": {"min": 800, "max": 3000, "currency": "USD"},
    "hourly": {"min": 65, "max": 120, "currency": "USD"},
}
