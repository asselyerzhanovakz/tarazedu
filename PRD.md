# EduAccess — Product Requirements Document (PRD)

## 1. Product vision

EduAccess is a spatial decision-support platform that helps education planners understand where educational opportunities are difficult to reach and compare potential infrastructure interventions.

**Positioning:** The intelligence layer for equitable education access.

**Initial geography:** Taraz, Kazakhstan.

**Initial user:** Education-planning analyst / municipal or regional education stakeholder.

**Core promise:** Turn fragmented location, population, capacity and transport data into transparent accessibility analysis and comparable intervention scenarios.

## 2. Problem hypothesis

Education infrastructure may be unevenly distributed relative to where school-age children live. Decision-makers may lack a single reproducible workflow to combine population, school capacity, travel impedance and alternative investment scenarios.

This is a hypothesis to validate through interviews and data, not a proven claim about Taraz.

## 3. Users and jobs-to-be-done

### Primary: education-planning analyst
- Identify areas with low modeled access.
- Compare central and peripheral areas.
- Understand the assumptions behind a score.
- Export an auditable report.

### Secondary: municipal planner
- Compare candidate school or route interventions.
- Estimate how many children may gain access.
- Compare cost-effectiveness under explicit assumptions.

### Research user
- Reproduce the methodology.
- Inspect data sources, versions and limitations.
- Export model inputs and outputs.

## 4. MVP scope

### Must have
- District / study-area inventory.
- School and amenity inventory.
- Interactive map.
- Travel-time assumptions panel.
- Composite screening indicator with separately visible components.
- Gaussian 2SFCA.
- Population-weighted Gini and Lorenz curve.
- Sensitivity analysis.
- CSV export.
- Data provenance and limitations panel.

### Should have
- Verified study-area polygons.
- Routed pedestrian travel times.
- Transit travel-time model.
- Candidate intervention locations.
- Capacity and cost inputs.
- Before / after comparison.

### Not in first MVP
- AI chatbot.
- User accounts and complex permissions.
- Automated global city ingestion.
- Predictive student outcomes.
- Automated construction recommendations.
- Public ranking of schools.

## 5. Product principles

1. Transparency over black-box AI.
2. Separate observed data from assumptions.
3. Show absolute access and inequality together.
4. No automatic construction recommendation without capacity, demand, cost and feasibility evidence.
5. Every metric has a definition, unit, source and version.
6. Never imply that proximity equals admission eligibility or school quality.

## 6. Core user journey

1. User opens Taraz dashboard.
2. User selects a district or school.
3. User inspects travel-time and 2SFCA measures.
4. User changes assumptions.
5. User compares scenarios.
6. In a later release, user selects a candidate intervention and reviews modeled before/after effects and cost assumptions.
7. User exports an auditable report.

## 7. Success metrics

### Product
- A first-time user can identify a low-access study area in under 3 minutes.
- A user can reproduce a scenario with the same inputs.
- Export includes input assumptions and data version.

### Research
- Share of critical inputs with authoritative sources.
- Error between modeled and observed travel times.
- Sensitivity of rankings to parameter choices.
- Stability of conclusions under uncertainty.

### Startup validation
- Number of qualified stakeholder interviews.
- Number of organizations willing to test a pilot.
- Number of pilot workflows completed.
- Evidence of willingness to pay (not just positive feedback).

## 8. Risks

- Incomplete or inaccurate source data.
- Ecological fallacy from area-level averages.
- Capacity values confused with available seats.
- Transit assumptions not matching actual service.
- School quality tiers embedding subjective bias.
- Model outputs mistaken for admission access or educational outcomes.
- Government procurement and data-access timelines.

## 9. Roadmap

Phase 1: data audit and discovery.
Phase 2: validated GIS and network analytics.
Phase 3: MVP product and usability testing.
Phase 4: pilot, evaluation and business-model validation.
