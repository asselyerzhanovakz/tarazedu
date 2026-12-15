# EduAccess — Methodology and validation plan

## Research question

How does modeled spatial access to school capacity vary across Taraz study areas, and how sensitive are the results to travel impedance and model assumptions?

## Measures

### 1. Approximate travel time

Current prototype:
- Haversine distance between two coordinates.
- Fixed road-network multiplier.
- Walking if distance is below a selected threshold.
- Otherwise access walk + assumed wait + bus ride.

This is a placeholder, not a routed journey model.

### 2. Gaussian distance decay

For travel time t and catchment threshold T:

`W(t) = exp(-0.5 * (t / (T/2.5))^2)` for `t <= T`, otherwise 0.

This functional form and its parameters must be justified and tested.

### 3. Two-step floating catchment area (2SFCA)

For school j:

`R_j = S_j / sum_k(P_k * W(t_kj))`

For study area i:

`A_i = sum_j(R_j * W(t_ij))`

Here S_j is an effective supply proxy, P_k is estimated child population and W is the travel-time decay. In the prototype, tier multipliers are illustrative. A validated version should use defensible capacity and should avoid arbitrary school-quality multipliers.

### 4. Weighted Gini

The weighted Gini summarizes inequality in the distribution of the modeled 2SFCA score across study areas, using child population as weights.

It must be reported alongside absolute accessibility. Low inequality does not imply adequate access.

### 5. Composite screening time

A weighted sum of nearest strong-school time and nearest amenity time. This is not a standard accessibility metric and must be presented as a transparent screening index, with its components visible.

## Validation plan

1. Ground-truth school and amenity coordinates.
2. Obtain official small-area population by school-age group.
3. Obtain enrolment, design capacity and available seats separately.
4. Build pedestrian network and transit network with service schedules.
5. Compare modeled times with observed routes / field travel samples.
6. Test alternative catchment thresholds and decay functions.
7. Run parameter uncertainty / Monte Carlo analysis.
8. Compare 2SFCA variants (e.g. enhanced 2SFCA) and document choices.
9. Ask local planners and school stakeholders to review face validity.
10. Publish data dictionary, code version, model parameters and limitations.

## Ethical and interpretive safeguards

- Do not label a district or school as “bad” based on access alone.
- Do not infer an individual child's access from area averages.
- Do not equate physical proximity with admission eligibility.
- Do not publish sensitive individual-level data.
- Document missingness and uneven data quality.
