# Human And Car Links

The example follows 100 fictional residents of 37 households in Alderbrook on November 26, 2026. Ten households each own a single identifiable car. Each car has one to three recorded adult drivers who live in its owner's household. Nineteen people drive a vehicle in this sample. The other 81 include 24 children. Age is measured in completed years on the reference date.

**Human** records first name, last name, age and primary occupation. **Car** records make, model and VIN. **Household** records a display name and residence. The ordinary class link `Household → has member → Human` records who lives together. Names are display values. Membership, ownership and driving each have their own stored links.

## Try it in Query

| Start | Functors or action | Result |
| --- | --- | --- |
| Car | Run `OBJ` and select Ford Focus | Gus Chen owns the car. Gus and Lena Chen drive it. Both arrows labeled `drive` and the separate `own` arrow reach the same car. |
| Ford Focus | `ONSCR(drive) → OINI → ONSCR(has member) → OINI` | Both drivers lead to the Chen household at 46 Willow Lane. This query is also in **Example queries**. |
| Chen household | `OPSCR(has member) → OFIN` | Gus, Lena, Kai and Mina Chen. Kai and Mina have no driving link. |
| Dev Diaz | `OPSCR(own) → OFIN` | The Volvo XC40. Dev and Elena Diaz drive it. |
| Ben Alder | `OPSCR(drive) → OFIN` | No cars. Six-year-old Ben has a membership link to the Alder household. |
| Human, with Car as target | `COUPLE(Human, Car)` | The two possible relationships are `drive` and `own`. |

Click a class or choose `OBJ` in the Instance Query Builder to browse its objects five at a time. Select a person or a car to see its attribute values and actual connections in the legacy diagram. The blue arrows also identify linked people on another object page.

The audit records the prior generation, the disposition of every driving and ownership link, and the chapter 10.12 review. [Population audit](../../doc/HBDS_HUMAN_CAR_AND_MAIL_AUDIT.md#residential-reference-populations)
