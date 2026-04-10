# Chandrayaan-2: Updated Assessment (2023 Revision)

## Revised Mission Evaluation

Following extensive post-mission analysis conducted between 2020 and 2023, the assessment of the Chandrayaan-2 Vikram lander mission has undergone significant revision. New evidence from multiple sources — including NASA's Lunar Reconnaissance Orbiter (LRO) imagery, ISRO's recovery of pre-impact telemetry data, and reanalysis of descent-phase instrument recordings — has substantially changed the understanding of what occurred during the September 7, 2019 descent and what scientific data was actually recovered.

**REVISED MISSION STATUS: SUBSTANTIALLY SUCCESSFUL** — While the soft landing was not achieved, significant descent-phase scientific data has been recovered, and the root cause of the landing anomaly has been definitively identified. The original classification of "Partially Successful" has been revised upward based on the recovered data and continued orbiter performance.

## NASA LROC Crash Site Identification

In September 2019, following the loss of communication with Vikram, NASA's Lunar Reconnaissance Orbiter Camera (LROC) was directed to image the intended landing area. Initial imaging attempts in September and October 2019 were inconclusive due to unfavorable lighting conditions and the small size of the debris field relative to the camera's resolution.

On November 11, 2019, NASA confirmed the identification of the Vikram impact site using before-and-after comparison imaging. Chennai-based engineer Shanmuga Subramanian independently located the debris field in LROC imagery and reported it to NASA, which subsequently confirmed the finding. The crash site was located at approximately 70.8810°S, 22.7840°E — approximately 600 meters northwest of the intended landing coordinates.

The LROC images revealed a primary impact point with a debris scatter field extending approximately 750 meters in a northwest direction, consistent with the lander's trajectory at the time of communication loss. The impact crater itself was estimated at approximately 2 meters in diameter, indicating that the lander struck the surface at a velocity significantly higher than the designed touchdown speed of less than 2 m/s.

Analysis of the debris distribution pattern, combined with trajectory reconstruction from the final telemetry, indicates the lander impacted the surface at an estimated velocity of approximately 50–60 m/s with a lateral component of approximately 10–15 m/s — well above survivable limits for the lander's structural design.

## Recovered Telemetry: 17 Seconds of Pre-Impact Data

In a significant development reported in 2023, ISRO engineers successfully recovered and decoded 17 seconds of telemetry data from the Vikram lander that had been received by the Indian Deep Space Network but had not been fully processed during the initial post-event analysis. This data covered the critical period from approximately 2.1 km altitude down to approximately 400 meters altitude, filling in the gap between the last confirmed telemetry point and the communication loss.

### Key Findings from Recovered Telemetry

1. **Thruster anomaly during braking phase**: The recovered data definitively established that the primary cause of the landing failure was a thruster anomaly during the fine braking phase, not a software error as initially suspected. One of the four 440 N liquid engines developed an asymmetric thrust output beginning at approximately 2.1 km altitude. The thrust imbalance generated an uncommanded torque that the attitude control system attempted to compensate for, but the compensation commands saturated the reaction control thrusters.

2. **GNC system performance**: The guidance, navigation, and control software actually performed correctly given the sensor inputs it received. The initial characterization of a "software anomaly" was inaccurate — the software responded as designed to the sensor data, but the physical thrust asymmetry created a situation outside the designed fault-tolerance envelope.

3. **Instrument functionality until 400 meters**: The telemetry confirms that all onboard instruments remained powered and functional until approximately 400 meters altitude. The RAMBHA Langmuir probe recorded near-surface plasma density measurements during the descent. ChaSTE thermal sensors recorded ambient temperature readings. The inertial measurement unit (IMU) provided continuous acceleration and rotation rate data throughout the descent.

4. **Communication loss mechanism**: The communication loss at 2.1 km was caused by the spacecraft attitude deviation exceeding the antenna beam width of the high-gain antenna, not by physical damage to the communication system. The lander's S-band transponder continued transmitting, but the spacecraft was no longer pointing its antenna toward Earth.

## Recovered Descent-Phase Scientific Data

The reprocessing of Vikram's descent telemetry yielded scientifically valuable data that had not been anticipated:

### Near-Surface Soil and Temperature Data

The ChaSTE instrument's thermal sensors, though designed for surface contact measurements, recorded calibrated ambient thermal radiation measurements during the descent from 35 km to 400 meters. These readings provide a vertical temperature profile of the near-surface thermal environment above the south polar landing site at approximately 70.9°S latitude.

Key measurements recovered:
- **Surface brightness temperature**: Measured at approximately -55°C (218 K) at the time of descent (local lunar morning, solar elevation ~12°), consistent with model predictions for the south polar region at that illumination angle.
- **Temperature gradient**: A measurable temperature decrease of approximately 15°C was recorded between 5 km and 400 meters altitude, consistent with the expected thermal radiation pattern from the lunar surface.
- **Thermal inertia estimates**: The rate of temperature change during the descent, combined with solar angle data, enabled an estimate of surface thermal inertia at the landing site of approximately 50–80 J m⁻² K⁻¹ s⁻¹/², consistent with loosely packed fine-grained regolith.

### Atmospheric/Exospheric Measurements

The RAMBHA Langmuir probe recorded electron density and temperature measurements from 35 km down to approximately 400 meters:
- **Electron density**: Measured at approximately 200–1,000 electrons/cm³ at altitudes between 35 km and 5 km, increasing to approximately 5,000–10,000 electrons/cm³ below 2 km altitude, likely due to the interaction of thruster exhaust gases with the solar wind.
- **Near-surface plasma**: The enhanced electron density below 2 km provides data on the plasma environment that future lunar landers will encounter during powered descent — a dataset that had never been obtained at the south pole.

### IMU Descent Dynamics Data

The inertial measurement unit data provides a complete record of the lander's six-degree-of-freedom motion during powered descent, including:
- Precise trajectory reconstruction down to 400 meters altitude
- Vibration signatures from the propulsion system, including the onset of the anomalous thrust asymmetry
- Attitude rates and accelerations during the off-nominal descent phase
- Aerodynamic drag data (negligible, as expected in the lunar vacuum) serving as calibration confirmation

## Root Cause Analysis: Thruster Anomaly

The comprehensive root cause analysis, completed in 2021 using the recovered telemetry, identified the following failure chain:

1. **Primary cause**: One of the four 440 N LAM (Liquid Apogee Motor) engines experienced a partial flow restriction in its oxidizer feed line, likely due to a thermal-induced material deposit that developed during the 45-day cruise phase in lunar orbit. This caused the engine to produce approximately 80% of its nominal thrust output.

2. **Cascading effect**: The 20% thrust deficit in one engine created a torque imbalance of approximately 85 N·m about the spacecraft's center of mass. The attitude control system's reaction control thrusters, rated at 22 N each, were insufficient to fully counteract this torque while simultaneously maintaining the planned descent trajectory.

3. **Trajectory deviation**: The lander deviated from the planned vertical descent trajectory at approximately 2.1 km altitude, developing an increasing lateral velocity component that reached approximately 15 m/s by 400 meters altitude.

4. **Attitude loss**: The spacecraft attitude deviated beyond the ±5° pointing budget for the high-gain antenna at approximately 2.1 km altitude, causing communication blackout despite continued lander functionality.

5. **Impact**: Based on trajectory reconstruction and LROC impact site analysis, the lander continued in an uncontrolled descent for approximately 25–30 seconds after 400 meters, impacting the surface at approximately 50–60 m/s at a location 600 meters from the intended landing site.

## Design Corrections Implemented for Chandrayaan-3

The lessons from the Vikram descent failure directly informed the redesign of the Chandrayaan-3 lander:

- **Propulsion redundancy**: Chandrayaan-3 retained the four-engine configuration but added more robust propellant filtration and thermal management for the oxidizer feed system.
- **Increased fault tolerance**: The GNC software was redesigned with a larger fault-tolerance envelope, including the ability to achieve a safe landing even with one engine producing as little as 50% rated thrust.
- **Additional sensors**: Chandrayaan-3 incorporated a laser Doppler velocimeter and an additional hazard detection camera to provide independent velocity and position measurements during terminal descent.
- **Broader landing zone**: The acceptable landing ellipse was expanded from 500 meters × 500 meters to approximately 4 km × 2.5 km, allowing the lander more flexibility to adjust its trajectory in response to anomalies.

## Current Orbiter Status

The Chandrayaan-2 orbiter continues to operate in its 100 km × 100 km circular polar orbit as of 2023, well beyond its designed one-year mission life. All eight scientific instruments remain functional. The orbiter has sufficient propellant reserves for orbital maintenance through at least 2025, and potentially through 2027 depending on solar activity levels and their effect on orbital decay rates.

The DFSAR instrument continues to accumulate radar observations of the south polar permanently shadowed regions, building up the most comprehensive subsurface mapping dataset of lunar polar ice deposits. This ongoing data collection complements ground-truth measurements obtained by Chandrayaan-3's Pragyan rover on the surface.

## Revised Mission Assessment Summary

The reclassification from "Partially Successful" to "Substantially Successful" is based on:

1. **Orbiter excellence**: All eight instruments performing beyond design life, producing over 80 terabytes of data.
2. **Recovered descent data**: Scientifically valuable temperature, plasma, and dynamics data recovered from the 35 km to 400 m altitude range.
3. **Root cause identification**: Definitive thruster anomaly identification enabled the successful Chandrayaan-3 design corrections.
4. **Engineering legacy**: Descent telemetry provided the first powered-descent environmental dataset from the lunar south pole.
5. **Continued operations**: Orbiter expected to remain operational through 2025, providing ongoing complementary data to Chandrayaan-3 surface measurements.
