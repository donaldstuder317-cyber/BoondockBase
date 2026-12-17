import { Car, Caravan, Tent, Truck } from 'lucide-react'

// One source of truth for how a vehicle clearance value is labelled and iconified.
export const CLEARANCE = {
  tent: { label: 'Tent', Icon: Tent },
  awd: { label: 'AWD', Icon: Car },
  '4x4': { label: '4x4', Icon: Truck },
  camper_van: { label: 'Camper Van', Icon: Caravan },
}
