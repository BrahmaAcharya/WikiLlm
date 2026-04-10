# Chandrayaan-3: India's Historic Lunar South Pole Landing

## Mission Overview

Chandrayaan-3 achieved what no nation had accomplished before — a successful soft landing in the lunar south polar region. Launched on July 14, 2023, at 14:35 IST aboard the LVM3-M4 launch vehicle from the Satish Dhawan Space Centre, Sriharikota, the mission placed the Vikram lander and Pragyan rover on the lunar surface at 69.37°S, 32.35°E on August 23, 2023, at 18:04 IST. India became the fourth country to achieve a lunar soft landing and the first to land near the south pole.

The mission exemplified ISRO's frugal engineering philosophy with a total budget of approximately ₹615 crore (roughly $75 million USD). This cost — less than the production budget of many Hollywood films — delivered a fully functional surface science platform at the most scientifically interesting region of the Moon, demonstrating that cost-effective space exploration at the highest level is achievable.

## Mission Design and Architecture

Unlike Chandrayaan-2, which used a combined orbiter-lander-rover architecture, Chandrayaan-3 was designed as a lander-rover mission with a propulsion module serving only as a carrier and communications relay. This simplified architecture eliminated the mass constraints imposed by a science-capable orbiter and allowed the lander to carry more propellant and enhanced avionics.

### Propulsion Module

The propulsion module weighed 2,148 kg (including propellant) and served as the spacecraft bus during Earth-bound and trans-lunar cruise phases. It carried a single scientific instrument — the Spectro-polarimetry of HAbitable Planet Earth (SHAPE) experiment — designed to study Earth's spectral signature from lunar distance as a reference for identifying potentially habitable exoplanets. The propulsion module performed all orbit-raising and lunar orbit insertion maneuvers before releasing the lander module in a 100 km × 100 km lunar orbit.

### Vikram Lander

The lander had a mass of 1,752 kg (including the rover and propellant) and was specifically redesigned to address every failure mode identified in the Chandrayaan-2 descent anomaly. Key design changes included:

- **Enhanced propulsion fault tolerance**: The four 800 N throttleable engines were designed to achieve a safe landing even with one engine underperforming by up to 50%. The propulsion system included improved oxidizer filtration and thermal conditioning of propellant feed lines.
- **Expanded landing zone**: The acceptable landing ellipse was increased to 4 km × 2.5 km, compared to the 500 m × 500 m target zone of Chandrayaan-2, providing significantly more margin for trajectory corrections during descent.
- **Laser Doppler Velocimeter (LDV)**: A new sensor providing independent velocity measurements during terminal descent, complementing the existing accelerometer and altimeter data.
- **Hazard detection and avoidance cameras**: Twin hazard detection cameras with onboard image processing to identify boulders and craters during the final 100 meters of descent and autonomously adjust the landing point.
- **Strengthened landing legs**: Each of the four landing legs was reinforced to absorb higher impact velocities, with a crushable aluminum honeycomb core designed to attenuate up to 3 m/s vertical velocity and 1 m/s horizontal velocity at touchdown.

### Landing Site Selection

The landing site at 69.37°S, 32.35°E was chosen based on a multi-mission evidence chain:

1. **Chandrayaan-1 hydroxyl data**: The M3 instrument's detection of enhanced hydroxyl (OH) concentrations at the 2.8–3.0 μm absorption band at high southern latitudes provided the initial scientific motivation for targeting the south polar region.
2. **Chandrayaan-2 cold-trap mapping**: The DFSAR radar mapping of permanently shadowed craters and thermal modeling of the south polar region identified areas with scientifically interesting thermal environments within reach of a safe landing site.
3. **Terrain safety analysis**: High-resolution imagery from the Chandrayaan-2 OHRC (0.32 m/pixel) and TMC-2 (5 m/pixel) was used to evaluate surface roughness, slope gradients, and boulder density at candidate landing sites.
4. **Illumination modeling**: Landing sites were evaluated for solar illumination duration during the planned 14-day surface mission, requiring at least 10 days of continuous sunlight for solar panel power generation.

## Powered Descent and Landing

The powered descent began on August 23, 2023, from a periapsis altitude of approximately 25 km. The descent was executed in four phases:

1. **Rough braking phase** (25 km → 7.4 km altitude): The four 800 N engines fired continuously to reduce horizontal velocity from approximately 1.68 km/s to near zero. Duration: approximately 11 minutes.
2. **Altitude hold phase** (7.4 km): A brief hover at 7.4 km altitude to allow the guidance computer to assess position and velocity errors and compute corrections for the fine braking phase.
3. **Fine braking phase** (7.4 km → 800 m): Controlled vertical descent with continuous attitude adjustments. The hazard detection cameras began imaging the surface during this phase.
4. **Terminal descent** (800 m → surface): Vertical descent at approximately 2 m/s with autonomous hazard avoidance. The lander identified a boulder-free zone and adjusted its trajectory by approximately 60 meters laterally to avoid a 1.2-meter boulder detected at 150 meters altitude.

Touchdown occurred at 18:04 IST with a vertical velocity of approximately 1.5 m/s and near-zero horizontal velocity — well within design margins. The landing was confirmed by the sudden cessation of Doppler shift in the S-band carrier signal and verified by post-landing images showing the shadow of the lander on the lunar surface.

## Surface Science Operations

### Pragyan Rover

The 26 kg Pragyan rover deployed from the Vikram lander via a ramp approximately 4 hours after landing. The six-wheeled rover was designed for a 14-Earth-day operational period (one lunar day) and carried two primary instruments:

#### Alpha Particle X-ray Spectrometer (APXS)

The APXS used curium-244 alpha-particle sources and silicon drift detectors to measure the elemental composition of lunar soil and rock samples. The instrument could detect elements from sodium (Z=11) to zirconium (Z=40) with detection limits of approximately 0.1–1% by weight for most elements.

APXS measurements at multiple locations near the landing site revealed the following elemental composition of the south polar regolith:

- **Sulfur (S)**: Detected at concentrations of approximately 1–3% by weight — significantly higher than typical lunar highland or mare samples. This was the first in-situ confirmation of elevated sulfur at the lunar south pole, consistent with volcanic sulfur deposits or solar wind implantation.
- **Aluminum (Al)**: Approximately 9–12% by weight, consistent with anorthositic highland crust composition.
- **Iron (Fe)**: Approximately 5–8% by weight, lower than mare basalts but consistent with south polar highland terrain.
- **Calcium (Ca)**: Approximately 8–11% by weight, again consistent with calcium-rich plagioclase feldspar in highland crust.
- **Titanium (Ti)**: Approximately 0.5–1.5% by weight, relatively low, indicating a feldspathic rather than basaltic composition.
- **Silicon (Si)**: Approximately 20–25% by weight, as expected for silicate-dominated lunar regolith.
- **Oxygen (O)**: Approximately 40–45% by weight (calculated from stoichiometry of identified mineral phases).

#### Laser Induced Breakdown Spectroscopy (LIBS)

The LIBS instrument fired focused laser pulses (Nd:YAG, 1064 nm, ~30 mJ per pulse) at lunar surface targets up to 5 meters from the rover, creating a plasma plume whose emission spectrum was analyzed by an onboard spectrometer covering the 200–800 nm wavelength range.

LIBS confirmed the APXS elemental detections and additionally identified:
- **Manganese (Mn)**: Trace concentrations consistent with pyroxene mineral phases.
- **Chromium (Cr)**: Detected at trace levels, indicating the presence of minor chromite or chrome-bearing pyroxene.

### Hydrogen Detection and Water Ice Implications

A critical finding from the Pragyan rover traverse was the detection of hydrogen signatures in the south polar regolith. While neither APXS nor LIBS directly measures hydrogen (H being too light for APXS and having no convenient LIBS emission line), the stoichiometric analysis of oxygen abundance relative to the measured cation concentrations revealed an oxygen excess that is most consistently explained by the presence of hydrated minerals or adsorbed water/hydroxyl species.

This finding is consistent with the orbital hydroxyl detections by Chandrayaan-1's M3 instrument and the water ice signatures mapped by Chandrayaan-2's DFSAR. The convergence of orbital remote sensing (Ch1 hydroxyl spectroscopy, Ch2 radar ice mapping) with Chandrayaan-3's in-situ surface chemistry provides the strongest evidence to date for accessible water resources at the lunar south pole.

## Vikram Lander Science Instruments

### Chandra's Surface Thermo-physical Experiment 2 (ChaSTE-2)

An upgraded version of the instrument lost on Chandrayaan-2's Vikram, ChaSTE-2 deployed a thermal probe 10 cm into the lunar regolith at the landing site. Measurements revealed:
- **Surface temperature**: Varied from approximately +50°C during lunar noon to -120°C at night at 69.37°S latitude.
- **Subsurface temperature gradient**: Temperature at 10 cm depth remained approximately -10°C to -20°C during the day, indicating very low thermal conductivity of the upper regolith layer.
- **Thermal conductivity**: Measured at approximately 0.004–0.01 W/m·K in the upper 10 cm, consistent with highly porous, vacuum-insulated fine-grained regolith.

### Instrument for Lunar Seismic Activity (ILSA)

ILSA, a MEMS-based accelerometer with sensitivity to ground motions as small as 50 nanometers, detected a seismic event on August 26, 2023 — a possible natural moonquake or meteorite impact approximately 100–300 km from the landing site. This represents the first seismic measurement from the lunar south pole.

### Radio Anatomy of Moon Bound Hypersensitive Ionosphere and Atmosphere – Dual Frequency (RAMBHA-DF)

RAMBHA-DF measured the near-surface plasma environment, finding electron densities of approximately 5 × 10⁵ to 2 × 10⁶ electrons/m³ near the surface during daytime, modulated by the solar zenith angle.

### NASA Laser Retroreflector Array (LRA)

A passive corner-cube retroreflector array provided by NASA, LRA will enable precise laser ranging to the Chandrayaan-3 landing site from Earth-based and orbital laser stations for decades, contributing to measurements of Earth-Moon distance, lunar libration, and tests of general relativity.

## Mission Timeline and Conclusion

The Pragyan rover operated for the full 14-day lunar day, traversing approximately 100 meters from the lander across the south polar surface. Both Vikram and Pragyan were placed in sleep mode on September 4, 2023, ahead of lunar nightfall, with the hope of reactivation after lunar sunrise on September 22, 2023. Neither unit responded to wake-up commands, indicating that the electronics did not survive the approximately -200°C temperatures of the two-week lunar night at 69.37°S — a known risk given that the mission was not designed for survival through lunar night.

## Mission Legacy

Chandrayaan-3's success established India as a leading spacefaring nation with demonstrated capability for precision soft landings on planetary bodies. The mission's scientific data provides ground-truth calibration for orbital measurements from Chandrayaan-1 and Chandrayaan-2, creating a three-mission dataset spanning 15 years of lunar south pole investigation that is unmatched by any other space agency.

The incorporation of lessons learned from Chandrayaan-2's lander failure into the successful Chandrayaan-3 design demonstrated ISRO's engineering resilience and systematic approach to failure analysis. The mission's frugal engineering approach — delivering a successful south polar landing for ₹615 crore (~$75M) — set a new benchmark for cost-effective planetary exploration.
