"""Synthetic training text, a separately worded test set, and a hand-written challenge set.

Train and test never share a sentence. Everything here is invented: it proves that the
pipeline works, not how it performs on the real job market. See docs/MODEL_CARD.md.
"""
import random

SCAM = {
    "train": [
        "Pay a refundable registration fee of Rs {n}99 to confirm your seat.",
        "Work from home and earn Rs {n}000 daily with simple copy paste work.",
        "No interview, direct joining after document verification.",
        "Contact HR on WhatsApp only for immediate selection.",
        "Send your Aadhaar, PAN card and bank details to receive the offer letter.",
        "Limited seats left, act now to block your position.",
        "Like YouTube videos and get paid Rs {n}50 per task.",
        "Security deposit for the laptop will be returned with your first salary.",
        "You have been selected, transfer the processing charge within 2 hours.",
        "Join our Telegram group to receive daily tasks and daily payout.",
        "No skills required, anyone can do this mobile job from home.",
        "Guaranteed income every week, weekly bonus for referring friends.",
        "Complete the training payment today and joining letter will be sent.",
        "Part time job for students and housewives, earn from home easily.",
        "Visa and ticket arranged, pay the agent before the departure date.",
        "Receive money in your account and forward it after keeping commission.",
        "Reply yes to claim your job, HR manager will message you shortly.",
        "Courier charge for the joining kit must be paid by the candidate.",
        "Your resume was found on a job portal, offer letter is ready now.",
        "Share the OTP to activate your employee account today.",
        "Withdraw your earnings after completing the deposit for the next level.",
        "Medical test and police verification amount is payable in advance.",
    ],
    "test": [
        "An onboarding kit charge of Rs {n}49 has to be cleared before your ID is made.",
        "Rate hotels on maps and earn up to Rs {n}500 per day.",
        "Your profile is shortlisted without any interview, reply fast.",
        "Text our manager on Telegram to unlock prepaid tasks.",
        "Share a photo of your debit card so that salary can be linked.",
        "Hurry, only 3 vacancies left and the offer expires tonight.",
        "Typing work at home, no qualification needed, instant withdrawal.",
        "Deposit Rs {n}000 for uniform and gate pass, fully refundable.",
    ],
}
LEGIT = {
    "train": [
        "You will build and maintain REST APIs with a team of {n} engineers.",
        "We are looking for {n}+ years of experience with React and TypeScript.",
        "The process has a recruiter call, a technical round and a final discussion.",
        "Salary range is {n} to 1{n} LPA depending on experience.",
        "Benefits include health insurance, paid leave and a learning budget.",
        "Responsibilities include code review, testing and on-call support.",
        "Apply through the careers page on our website with your resume.",
        "We never charge candidates any fee at any stage of hiring.",
        "Experience with SQL, Docker and cloud deployment is a plus.",
        "This is a hybrid role with three days a week in the office.",
        "You will report to the engineering manager and mentor interns.",
        "Freshers with strong fundamentals are welcome to apply.",
        "Prepare weekly reports for stakeholders and maintain dashboards.",
        "A background check is completed after the offer is accepted.",
        "Good written communication and attention to detail are important.",
        "The internship lasts {n} months with a monthly stipend.",
        "Interviews take place at our office or over a video call.",
        "Candidates should have a degree in computer science or a related field.",
        "You will support customers by phone and email during business hours.",
        "Monthly salary with provident fund, medical cover and travel allowance.",
        "Visit local schools and hospitals and keep accurate records.",
        "Work closely with sales, finance and operations on the yearly plan.",
        "The team ships to production every week and shares on-call duty.",
        "Two references are requested before the final offer.",
        "Prior experience in retail, hospitality or logistics is useful.",
        "Send your CV and a short cover letter by email.",
        "You own features from idea to release and measure their impact.",
        "Knowledge of accounting software and GST returns is required.",
        "Training is provided by the company during the first month.",
        "We value inclusive hiring and offer flexible working hours.",
        "Investigate incidents, write clear reports and suggest fixes.",
        "Design tests, automate checks and track defects with developers.",
        "The role is based in Pune with occasional travel to client sites.",
        "Build data models and explain results to business users.",
    ],
    "test": [
        "Own the billing service end to end and improve its reliability.",
        "Shortlisted candidates complete a take-home exercise and two interviews.",
        "Compensation is between {n} and 1{n} lakh per year plus insurance.",
        "Work with designers to ship accessible interfaces.",
        "Knowledge of Python, PostgreSQL and message queues is expected.",
        "Our office is near the metro and offers flexible hours.",
        "Analyse customer data and present findings to the product team.",
        "Applicants are not asked for money at any point in recruitment.",
        "Write unit tests and take part in design reviews.",
        "The probation period is {n} months with a written review.",
    ],
}


def compose(kind: dict, split: str, rng: random.Random, k: int) -> list[str]:
    return [s.format(n=rng.randint(2, 9)) for s in rng.sample(kind[split], k)]


def generate(split: str, n: int, seed: int) -> tuple[list[str], list[int]]:
    """Mixed text on purpose: scams borrow professional sentences to look real."""
    rng = random.Random(seed)
    texts, labels = [], []
    for i in range(n):
        scam = i % 2 == 0
        parts = (compose(SCAM, split, rng, rng.randint(1, 3)) + compose(LEGIT, split, rng, rng.randint(0, 3))
                 if scam else compose(LEGIT, split, rng, rng.randint(2, 5)))
        rng.shuffle(parts)
        texts.append(" ".join(parts))
        labels.append(int(scam))
    return texts, labels


# (is_scam, company, text) - written by hand, never used for training. Includes tricky honest posts.
CHALLENGE = [
    (1, "Infosys", "Dear candidate, Infosys has shortlisted your CV for the post of Process Executive. To confirm, a refundable security deposit of Rs 2,450 is required. Write to infosys.hr.desk@freemail.example"),
    (1, "", "Hi, I am Priya from a digital marketing agency. We need people to subscribe to YouTube channels and get paid Rs 50 each. Daily payout. Message me on Telegram."),
    (1, "Amazon", "Amazon work from home packing job. Salary 45000 per month. No interview. Laptop and parcel box given after you pay Rs 1,500 for courier insurance."),
    (1, "SkyJet Aviation", "Airport ground staff urgent vacancy 10th pass. Gate pass and uniform charges 3200 payable before joining. Limited seats. WhatsApp your documents."),
    (1, "Global Payroll", "Payment processing agent: receive funds in your bank account, keep 8 percent and forward the rest the same day. No experience required."),
    (1, "TechBridge", "Congratulations! Your resume was selected for Software Trainee. Training fee 15000 is refunded after 6 months of service. Offer letter within 24 hours of payment."),
    (1, "Wipro", "Wipro off campus drive, direct selection for 2026 batch. Send Aadhaar and bank details to wipro-careers@quickhire.xyz to generate employee id."),
    (1, "", "Simple copy paste work, earn Rs 3000 to 8000 daily from mobile. Anyone can do. Join now, only few slots left."),
    (1, "Northline Exports", "Data entry operator, home based, 28000 monthly. An agreement will be sent to you. If work is not finished in time you must pay the penalty shown in the agreement."),
    (1, "Harbor Mystery Shoppers", "As a mystery shopper you will deposit the cheque we send, buy gift cards from the store and share the codes with your supervisor."),
    (1, "Crestview", "We came across your profile and would like to offer you the remote assistant role at 2,000 dollars weekly. Our HR will conduct the interview on Telegram. Kindly share your full name and bank name."),
    (1, "Canada Visa Jobs", "Farm workers needed in Canada, free food and room. Visa guaranteed. Processing amount must be sent today only to hold your file."),
    (0, "Lumen Labs", "Backend engineer. You will design APIs in FastAPI and Postgres. Two technical rounds and a culture chat. 12-18 LPA. Apply at lumenlabs.example/careers."),
    (0, "Oakfield School", "Primary teacher needed from January. B.Ed required. Interviews are held on campus. We do not charge any registration fee."),
    (0, "Riverstone Retail", "Store associate, no experience needed, we train you on the job at our cost. Monthly salary 18,000 plus PF and ESI. Walk in with your resume."),
    (0, "Kite & Co", "Small bakery hiring a delivery rider. Monthly pay 16,000 plus fuel. Call or WhatsApp the shop between 10 and 6 to fix a time to meet."),
    (0, "Fintrack", "Fraud analyst. Investigate suspicious payment patterns, registration fee scams and mule accounts. SQL required. Hybrid, Pune."),
    (0, "Medway Hospital", "Staff nurse, night shift. Valid registration with the state nursing council needed. Panel interview, then a reference check."),
    (0, "Brightpath", "Internship for final-year students, 3 months, stipend 15,000 a month. Selection is by assignment and one video call. Certificate on completion."),
    (0, "Delta Logistics", "Urgent hiring: warehouse supervisor to join within two weeks. 4 years of experience. PAN and bank details are collected by HR after joining."),
    (0, "Pixelroot", "Freelance video editor, paid per project through invoice. Send your portfolio link. A short paid trial edit is part of the selection."),
    (0, "GreenGrid", "Customer support executive, work from home. Company laptop is provided free. Never pay anyone who asks for a deposit in our name."),
    (0, "Orbit Payments", "Product manager for our UPI payment gateway. Work with banks on deposit and refund flows. 6 years of product experience."),
    (0, "Summit NGO", "Field coordinator in Baramulla. Local travel, community meetings, monthly reports. Apply by email with a cover letter before 30 January."),
]
