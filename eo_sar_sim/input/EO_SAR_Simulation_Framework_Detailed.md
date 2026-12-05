# EO/SAR Acquisition Simulation Framework - Detailed Design

## Executive Summary
This document defines the complete methodology for regenerating:
- 196 AOIs
- 402 Target Areas (TA)
- 94 Coverage Areas (CA)
- Monthly AR Catalog (~3000 AR)
- Monthly Scene Production (~18000 scenes)

## AOI Generation Rules
### AOI Categories
1. Maritime Chokepoints
2. Energy Infrastructure
3. Military Air Bases
4. Naval Bases
5. Intelligence Sites
6. Telecom & Subsea Cables
7. Ports & Logistics
8. Disaster Monitoring
9. Arctic Monitoring

### Priority Weights
P1 = 25%
P2 = 45%
P3 = 20%
P4 = 10%

## Target Area Generation
### Normal AOIs
- Critical AOIs: 2 TA each
- Secondary AOIs: 1 TA each

### Disaster AOIs (AOI177-AOI186)
- 10 TA each
- Distributed across affected region

### TA Area Model
Infrastructure: 9 km2
Air Base: 9 km2
Port: 9 km2
Refinery: 9 km2
Earthquake: 100 km2
Volcano: 100 km2
Flood: 10000 km2
Wildfire: 10000 km2
Cyclone: 10000 km2

## Coverage Area Generation
### AOIs using Coverage Areas
AOI021-AOI036
AOI145
AOI146
AOI195
AOI196

### Coverage Count
Target ~94 CA

### Coverage Size Ranges
South China Sea: 40,000-80,000 km2
East China Sea: 30,000-60,000 km2
Northern Sea Route: 80,000-150,000 km2
Cable Corridors: elongated strips
GIUK Gap: 50,000-100,000 km2

## Sensor Model
### EO_VHR
Resolution: 0.3 m
Swath: 8 km
Nominal Scene: 64 km2

### SAR Spotlight
Resolution: 0.4 m
Swath: 10 km
Nominal Scene: 100 km2
Usage: target monitoring only

### SAR Stripmap
Resolution: 3 m
Swath: 30 km
Nominal Scene: 900 km2

### SAR ScanSAR
Resolution: 15 m
Swath: 100 km
Nominal Scene: 10000 km2

## Acquisition Request Strategy
### Planned AR
85% of total requests

### Triggered AR
15% of total requests

### Monthly Distribution
Planned Target: 2200
Planned Coverage: 400
Triggered: 400
Total: 3000

## Trigger Catalog
Natural:
- Earthquake
- Flood
- Wildfire
- Cyclone
- Volcano
- Tsunami

Security:
- Military Escalation
- Naval Deployment
- Missile Launch

Infrastructure:
- Cable Cut
- Oil Spill
- Port Disruption

## Latency Rules
Earthquake: 15-60 min
Flood: 1-6 h
Wildfire: 10-120 min
Cyclone: 6-24 h
Missile Launch: 5-30 min
Naval Deployment: 1-12 h
Cable Cut: 30 min-24 h
Oil Spill: 30 min-6 h

## Monitoring Plans
SINGLE_SHOT
DAILY
EVERY_48H
TWICE_WEEKLY
WEEKLY
POST_EVENT_SERIES

## Scene Production Model
### Target Monitoring
EO_VHR = 1 scene/revisit
SPOTLIGHT = 1 scene/revisit
STRIPMAP = 2 scenes/revisit

### Coverage Monitoring
STRIPMAP = 8 scenes/revisit
SCANSAR = 12 scenes/revisit

## Event Templates
Earthquake = 6 revisits x 2 scenes
Flood = 4 revisits x 12 scenes
Wildfire = 8 revisits x 6 scenes
Cyclone = 4 revisits x 12 scenes
Volcano = 6 revisits x 2 scenes
Military Escalation = 12 revisits x 1 scene
Naval Deployment = 10 revisits x 2 scenes
Missile Launch = 8 revisits x 1 scene
Cable Cut = 4 revisits x 4 scenes
Oil Spill = 5 revisits x 8 scenes

## AR Schema Data Dictionary
AR_ID: Unique request identifier
AOI_ID: AOI identifier
AOI_Name: AOI name
Target_ID: TA_ID or CA_ID
Collection_Type: Target/Coverage
TA_ID: Target Area identifier
CA_ID: Coverage Area identifier
AR_Mode: Planned/Triggered
Trigger_Type: Event type
Event_Time_UTC: Event occurrence time
Submission_Time_UTC: Request creation time
Submission_Latency_Min: Event-to-request latency
Priority: P1/P2/P3/P4
Sensor_Type: EO/SAR
Acquisition_Mode: EO_VHR/SPOTLIGHT/STRIPMAP/SCANSAR
Required_GSD_m: Requested resolution
Max_Cloud_Cover_pct: EO constraint
Acq_Window_Start_UTC: Window start
Acq_Window_End_UTC: Window end
Requested_Response_Time_h: SLA
Recurrent_Monitoring: Y/N
Monitoring_Plan: Revisit strategy
Revisit_Interval_h: Revisit cadence
Planned_Revisits: Number of collections
Expected_Scenes_Per_Revisit: Nominal production
Expected_Total_Scenes: Total scenes
Expected_Coverage_km2: AOI/TA/CA area
Status: Open/Scheduled/Acquired/Failed
Collection_Status: Planning state

## Consistency Rules
1. Coverage never uses Spotlight.
2. Triggered AR require Event_Time_UTC.
3. Planned AR have empty Trigger_Type.
4. Expected_Total_Scenes = Planned_Revisits x Expected_Scenes_Per_Revisit.
5. Coverage uses Stripmap or ScanSAR only.
6. Target monitoring may use EO_VHR, Spotlight or Stripmap.
7. AOI_Name must always be populated.
8. All timestamps UTC ISO-8601.

## Calibration Objective
Target monthly production:
17,500 - 18,500 scenes
Nominal target:
18,000 scenes
