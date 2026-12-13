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
constexpr double SceneryHorizonActivationAltitudeM = 1000.0;
constexpr double SceneryHorizonFullRangeAltitudeM = 10000.0;

/**
 * Calculate the terrain range required to cover the viewer's geometric horizon.
 *
 * At low altitude this preserves FlightGear's existing visibility/static-LOD
 * limit. Between 1 km and 10 km AGL the range expands smoothly toward the
 * geometric horizon, subject to a configurable cap. Atmospheric visibility
 * remains a separate weather/rendering concern; this value controls terrain
 * tile scheduling and the outer terrain LOD cutoff only.
 *
 * A non-positive highAltitudeMaxRangeM disables the extension and preserves
 * the legacy range.
 */
inline double highAltitudeSceneryRangeM(double altitudeAglM,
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

    if (!std::isfinite(highAltitudeMaxRangeM) || highAltitudeMaxRangeM <= 0.0)
        return legacyRange;

    const double altitude =
        std::isfinite(altitudeAglM) ? std::max(0.0, altitudeAglM) : 0.0;
    if (altitude <= SceneryHorizonActivationAltitudeM)
        return legacyRange;

    const double rangeCap = std::max(legacyLimit, highAltitudeMaxRangeM);
    const double horizonM =
        std::sqrt(altitude * (2.0 * SceneryEarthMeanRadiusM + altitude));
    const double blend = std::min(1.0, std::max(0.0,
        (altitude - SceneryHorizonActivationAltitudeM) /
        (SceneryHorizonFullRangeAltitudeM - SceneryHorizonActivationAltitudeM)));
    const double expandedRange = legacyRange + (horizonM - legacyRange) * blend;

    return std::min(std::max(legacyRange, expandedRange), rangeCap);
}

} // namespace flightgear
