/*
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * High-altitude scenery range calculation.
 */

#pragma once

#include <algorithm>
#include <cmath>

namespace flightgear
{

// Mean Earth radius used for the geometric line-of-sight horizon approximation.
constexpr double SceneryEarthMeanRadiusM = 6371008.8;

/**
 * Calculate the terrain range required to cover the viewer's geometric horizon.
 *
 * At low altitude this preserves FlightGear's existing visibility/static-LOD
 * limit. As altitude increases, the range expands to the geometric horizon,
 * subject to a configurable cap. Atmospheric visibility remains a separate
 * weather/rendering concern; this value controls terrain tile scheduling and
 * the outer terrain LOD cutoff only.
 *
 * A non-positive highAltitudeMaxRangeM disables the extension and preserves
 * the legacy range.
 */
inline double highAltitudeSceneryRangeM(double altitudeM,
                                        double atmosphericVisibilityM,
                                        double legacyMaxRangeM,
                                        double highAltitudeMaxRangeM) noexcept
{
    const double legacyLimit =
        std::isfinite(legacyMaxRangeM) ? std::max(0.0, legacyMaxRangeM) : 0.0;
    const double visibility =
        std::isfinite(atmosphericVisibilityM)
            ? std::max(0.0, atmosphericVisibilityM)
            : 0.0;
    const double legacyRange = std::min(visibility, legacyLimit);

    const double configuredCap =
        std::isfinite(highAltitudeMaxRangeM)
            ? std::max(0.0, highAltitudeMaxRangeM)
            : 0.0;
    const double rangeCap = std::max(legacyLimit, configuredCap);

    if (rangeCap <= legacyRange || rangeCap <= 0.0)
        return legacyRange;

    const double altitude =
        std::isfinite(altitudeM) ? std::max(0.0, altitudeM) : 0.0;
    const double horizonM =
        std::sqrt(altitude * (2.0 * SceneryEarthMeanRadiusM + altitude));

    return std::min(std::max(legacyRange, horizonM), rangeCap);
}

} // namespace flightgear
