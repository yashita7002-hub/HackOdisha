import type { CheckResponse } from "./types";

export const mockResponse: CheckResponse = {
  medicines: [
    { input: "Dolo", generic: "paracetamol" },
    { input: "Combiflam", generic: ["ibuprofen", "paracetamol"] },
    { input: "Ecosprin", generic: "aspirin" },
    { input: "Warf", generic: "warfarin" },
  ],
  interactions: [
    {
      pair: ["warfarin", "aspirin"],
      severity: "severe",
      confidence: "medium",
      needsReview: true,
      explanation:
        "Both drugs affect bleeding risk, so using them together raises the chance of serious bleeding.",
      advice: "Do not combine without a doctor's guidance. Consult a pharmacist.",
      evidenceQuote: "Concomitant use may increase the risk of bleeding.",
      modelVotes: [
        {
          model: "model-a",
          severity: "severe",
          reasoning:
            "Antiplatelet activity from aspirin combined with warfarin anticoagulation substantially elevates gastrointestinal and systemic bleeding risk.",
        },
        {
          model: "model-b",
          severity: "severe",
          reasoning:
            "Label evidence notes concomitant use increases bleeding risk; dual antithrombotic effects require clinical supervision.",
        },
        {
          model: "model-c",
          severity: "moderate",
          reasoning:
            "Low-dose aspirin is occasionally co-prescribed under close INR monitoring, though bleeding risk remains clinically significant.",
        },
      ],
    },
    {
      pair: ["warfarin", "ibuprofen"],
      severity: "severe",
      confidence: "high",
      needsReview: false,
      explanation:
        "NSAIDs like ibuprofen irritate the stomach lining and impair platelet function, compounding warfarin's bleeding risk.",
      advice:
        "Avoid taking ibuprofen with warfarin unless specifically directed by your prescribing doctor.",
      evidenceQuote:
        "NSAIDs may increase the risk of serious gastrointestinal bleeding when administered with oral anticoagulants.",
      modelVotes: [
        {
          model: "model-a",
          severity: "severe",
          reasoning:
            "Ibuprofen adds mucosal injury and platelet inhibition on top of warfarin anticoagulation, strongly elevating GI hemorrhage risk.",
        },
        {
          model: "model-b",
          severity: "severe",
          reasoning:
            "Concomitant NSAID and anticoagulant therapy is a well-documented major bleeding hazard in drug labeling.",
        },
        {
          model: "model-c",
          severity: "severe",
          reasoning:
            "High risk of gastrointestinal and systemic bleeding; alternative analgesia should be discussed with a clinician.",
        },
      ],
    },
    {
      pair: ["paracetamol", "warfarin"],
      severity: "severe",
      confidence: "low",
      needsReview: true,
      explanation:
        "Repeated or high-dose paracetamol can potentiate warfarin's anticoagulant effect and raise INR over several days.",
      advice:
        "Occasional low doses may be tolerated, but regular use requires INR monitoring. Check with a pharmacist before taking together.",
      evidenceQuote:
        "High daily doses of acetaminophen for several consecutive days may enhance the anticoagulant effect of warfarin.",
      modelVotes: [
        {
          model: "model-a",
          severity: "moderate",
          reasoning:
            "Paracetamol can elevate INR when taken consistently above 2 g/day, warranting caution and closer monitoring.",
        },
        {
          model: "model-b",
          severity: "minor",
          reasoning:
            "Short-term, standard single doses generally have minimal clinical impact on anticoagulation compared with NSAIDs.",
        },
        {
          model: "model-c",
          severity: "severe",
          reasoning:
            "Label warnings highlight clinically meaningful INR elevation and bleeding events with sustained concurrent use.",
        },
      ],
    },
    {
      pair: ["aspirin", "ibuprofen"],
      severity: "moderate",
      confidence: "medium",
      needsReview: false,
      explanation:
        "Taking two NSAIDs together increases stomach irritation and bleeding risk, and ibuprofen can reduce aspirin's cardioprotective effect.",
      advice:
        "Space doses carefully if prescribed low-dose aspirin, or ask a pharmacist about safer alternatives.",
      evidenceQuote:
        "Ibuprofen may interfere with the antiplatelet effect of low-dose aspirin and additive GI toxicity may occur.",
      modelVotes: [
        {
          model: "model-a",
          severity: "moderate",
          reasoning:
            "Concurrent NSAID exposure raises gastrointestinal ulcer risk and may competitively block aspirin's COX-1 binding.",
        },
        {
          model: "model-b",
          severity: "moderate",
          reasoning:
            "Labeling warns of reduced cardioprotective aspirin efficacy and cumulative GI mucosal irritation.",
        },
        {
          model: "model-c",
          severity: "minor",
          reasoning:
            "Single occasional doses carry modest risk, though routine overlap should be avoided or timed apart.",
        },
      ],
    },
    {
      pair: ["paracetamol", "ibuprofen"],
      severity: "minor",
      confidence: "high",
      needsReview: false,
      explanation:
        "These medicines act through different pathways and do not have a direct harmful interaction, though combination products can make double-dosing easy.",
      advice:
        "Watch total daily paracetamol intake across combination tablets like Combiflam and single-ingredient tablets like Dolo.",
      evidenceQuote:
        "No clinically significant pharmacokinetic interaction was observed; monitor cumulative acetaminophen dose when using fixed combinations.",
      modelVotes: [
        {
          model: "model-a",
          severity: "minor",
          reasoning:
            "No direct pharmacodynamic conflict; main practical concern is unintentional duplicate paracetamol dosing.",
        },
        {
          model: "model-b",
          severity: "minor",
          reasoning:
            "Commonly co-formulated, with low interaction risk provided daily maximum doses are respected.",
        },
        {
          model: "model-c",
          severity: "minor",
          reasoning:
            "Safe to alternate or combine short-term when cumulative paracetamol limits are tracked.",
        },
      ],
    },
    {
      pair: ["paracetamol", "aspirin"],
      severity: "unknown",
      confidence: "low",
      needsReview: true,
      explanation:
        "Insufficient label evidence was retrieved to confirm a standardized interaction profile for this specific pairing.",
      advice:
        "Confirm appropriate dosing and overlap precautions with a pharmacist before taking them together.",
      evidenceQuote: "",
      modelVotes: [
        {
          model: "model-a",
          severity: "unknown",
          reasoning: "No label evidence found.",
        },
        {
          model: "model-b",
          severity: "unknown",
          reasoning: "No label evidence found.",
        },
        {
          model: "model-c",
          severity: "unknown",
          reasoning: "No label evidence found.",
        },
      ],
    },
  ],
};
