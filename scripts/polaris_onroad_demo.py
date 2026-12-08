#!/usr/bin/env python3
"""Live bench/road-demo state publisher for Xiaomi MIX 2S (polaris) native openpilot:
- Keeps UI in live Onroad AugmentedRoadView using native Sony IMX363 + Adreno 630 modeld.
- Publishes active driving speed (60 km/h, MAX 80) so modeld outputs full dynamic curves,
  lane lines, road edges, and lead predictions.
- Bridges real-time modelV2.leadsV3 -> radarState.leadOne/leadTwo so lead-car tracking
  triangles render live on cars in view!
"""
import os
import time
from opendbc.car.car_helpers import get_demo_car_params
from openpilot.cereal import messaging
from openpilot.common.params import Params
from openpilot.common.version import terms_version, training_version


def main():
  params = Params()
  params.put("HasAcceptedTerms", terms_version, block=True)
  params.put("CompletedTrainingVersion", training_version, block=True)
  CP = get_demo_car_params()
  CP.openpilotLongitudinalControl = True
  params.put("CarParams", CP.to_bytes(), block=True)

  # Configurable simulated ego speed (default 60 km/h = 16.67 m/s for dynamic path & lead inference)
  v_ego_kmh = float(os.getenv("POLARIS_DEMO_SPEED_KMH", "60"))
  v_ego_ms = v_ego_kmh / 3.6
  v_cruise_kmh = float(os.getenv("POLARIS_DEMO_MAX_KMH", "80"))

  pm = messaging.PubMaster([
    "pandaStates",
    "deviceState",
    "carParams",
    "carState",
    "selfdriveState",
    "extrinsicsCalibration",
    "radarState",
  ])
  sm = messaging.SubMaster(["modelV2"])

  while True:
    sm.update(0)

    # 1. pandaStates: ignition ON so ui_state.started = True
    m_panda = messaging.new_message("pandaStates", 1)
    m_panda.pandaStates[0].pandaType = "dos"
    m_panda.pandaStates[0].ignitionLine = True
    pm.send("pandaStates", m_panda)

    # 2. deviceState: started=True, tizi
    m_dev = messaging.new_message("deviceState")
    m_dev.deviceState.started = True
    m_dev.deviceState.deviceType = "tizi"
    pm.send("deviceState", m_dev)

    # 3. carParams
    m_cp = messaging.new_message("carParams")
    m_cp.carParams = CP
    pm.send("carParams", m_cp)

    # 4. carState: 60 km/h active cruise, MAX 80 km/h
    m_cs = messaging.new_message("carState")
    m_cs.carState.vEgo = v_ego_ms
    m_cs.carState.vEgoCluster = v_ego_ms
    m_cs.carState.vCruise = v_cruise_kmh
    m_cs.carState.vCruiseCluster = v_cruise_kmh
    m_cs.carState.cruiseState.enabled = True
    m_cs.carState.cruiseState.available = True
    m_cs.carState.cruiseState.speed = v_cruise_kmh / 3.6
    pm.send("carState", m_cs)

    # 5. selfdriveState: engaged HUD
    m_ss = messaging.new_message("selfdriveState")
    m_ss.selfdriveState.enabled = True
    m_ss.selfdriveState.active = True
    m_ss.selfdriveState.state = "enabled"
    pm.send("selfdriveState", m_ss)

    # 6. extrinsicsCalibration: calibrated identity so ModelRenderer draws live 3D path & lanes
    m_cal = messaging.new_message("extrinsicsCalibration")
    m_cal.valid = True
    m_cal.extrinsicsCalibration.calStatus = "calibrated"
    m_cal.extrinsicsCalibration.calPerc = 100
    m_cal.extrinsicsCalibration.rpyCalib = [0.0, 0.0, 0.0]
    m_cal.extrinsicsCalibration.wideFromDeviceEuler = [0.0, 0.0, 0.0]
    pm.send("extrinsicsCalibration", m_cal)

    # 7. radarState: bridge real Adreno 630 modelV2.leadsV3 -> leadOne / leadTwo for live chevron overlay
    m_rad = messaging.new_message("radarState")
    m_rad.valid = True
    if sm.seen["modelV2"]:
      leads = sm["modelV2"].leadsV3
      for idx, field in ((0, "leadOne"), (1, "leadTwo")):
        if len(leads) > idx and leads[idx].prob > 0.5 and len(leads[idx].x) > 0:
          ld = getattr(m_rad.radarState, field)
          ld.present = True
          ld.dRel = max(float(leads[idx].x[0]) - 1.5, 1.0)
          ld.yRel = -float(leads[idx].y[0]) if len(leads[idx].y) > 0 else 0.0
          ld.vRel = float(leads[idx].v[0]) if len(leads[idx].v) > 0 else 0.0
          ld.vLead = max(v_ego_ms + ld.vRel, 0.0)
          ld.vLeadK = ld.vLead
          ld.modelProb = float(leads[idx].prob)
    pm.send("radarState", m_rad)

    time.sleep(0.05)  # 20 Hz


if __name__ == "__main__":
  main()
