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

constexpr double SceneryAtmosphereScaleHeightM = 8400.0;
constexpr double SceneryVisibilityContrastThreshold = 3.912;

/**
 * Estimate ground-target visibility from an elevated observer.
 *
 * The surface meteorological visibility defines sea-level extinction. We
 * integrate an exponential air-density profile along the straight
 * observer-to-ground line of sight, then solve for the 5% contrast threshold.
 * This allows visibility to increase with altitude without disabling haze or
 * weather visibility. Sea-level target elevation is a conservative assumption.
 */
inline double altitudeAdjustedAtmosphericVisibilityM(
    double altitudeAglM,
    double surfaceVisibilityM) noexcept
{
    if (!std::isfinite(altitudeAglM) || altitudeAglM <= 0.0 ||
        !std::isfinite(surfaceVisibilityM) || surfaceVisibilityM <= 0.0) {
        return 0.0;
    }

    const double altitudeM = altitudeAglM;
    const double surfaceVisibility = surfaceVisibilityM;
    const double observerRadiusM = SceneryEarthMeanRadiusM + altitudeM;
    const double horizonAngle = std::acos(
        SceneryEarthMeanRadiusM / observerRadiusM);
    const double horizonArcM = SceneryEarthMeanRadiusM * horizonAngle;

    auto opticalDepthToGround = [&](double centralAngle) {
        const double targetX = SceneryEarthMeanRadiusM * std::cos(centralAngle);
        const double targetY = SceneryEarthMeanRadiusM * std::sin(centralAngle);
        const double deltaX = targetX - observerRadiusM;
        const double deltaY = targetY;
        const double pathLengthM = std::hypot(deltaX, deltaY);

        constexpr int IntegrationSegments = 24;
        double weightedDensity = 0.0;
        for (int i = 0; i <= IntegrationSegments; ++i) {
            const double fraction =
                static_cast<double>(i) / IntegrationSegments;
            const double x = observerRadiusM + fraction * deltaX;
            const double y = fraction * deltaY;
            const double pathAltitudeM = std::max(
                0.0, std::hypot(x, y) - SceneryEarthMeanRadiusM);
            const double density = std::exp(
                -pathAltitudeM / SceneryAtmosphereScaleHeightM);
            const double weight = (i == 0 || i == IntegrationSegments)
                ? 0.5 : 1.0;
            weightedDensity += weight * density;
        }

        const double integratedAirMassM =
            pathLengthM * weightedDensity / IntegrationSegments;
        return SceneryVisibilityContrastThreshold *
            integratedAirMassM / surfaceVisibility;
    };

    if (opticalDepthToGround(horizonAngle) <=
        SceneryVisibilityContrastThreshold) {
        return horizonArcM;
    }

    double lowAngle = 0.0;
    double highAngle = horizonAngle;
    for (int iteration = 0; iteration < 32; ++iteration) {
        const double middleAngle = 0.5 * (lowAngle + highAngle);
        if (opticalDepthToGround(middleAngle) <=
            SceneryVisibilityContrastThreshold) {
            lowAngle = middleAngle;
        } else {
            highAngle = middleAngle;
        }
    }

    return SceneryEarthMeanRadiusM * lowAngle;
}

/**
 * Calculate a bounded terrain range from AGL height, atmosphere and tile limits.
 *
 * At low altitude this preserves FlightGear's existing visibility/static-LOD
 * limit. Between 1 km and 10 km AGL the range expands smoothly toward the usable
 * geometric horizon. Atmospheric extinction is integrated along a curved-Earth
 * observer-to-ground path using an exponential density profile, so visibility
 * increases with observer altitude without disabling weather haze or METAR input.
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
            : legacyLimit;
    const double legacyRange = std::min(visibility, legacyLimit);

    if (!std::isfinite(highAltitudeMaxRangeM) || highAltitudeMaxRangeM <= 0.0)
        return legacyRange;

    const double altitude =
        std::isfinite(altitudeAglM) ? std::max(0.0, altitudeAglM) : 0.0;
    if (altitude <= SceneryHorizonActivationAltitudeM)
        return legacyRange;

    const double rangeCap = std::max(legacyLimit, highAltitudeMaxRangeM);
    // Surface distance to the geometric horizon. Keep this in the same
    // arc-distance domain as altitudeAdjustedAtmosphericVisibilityM().
    const double horizonM = SceneryEarthMeanRadiusM * std::acos(
        SceneryEarthMeanRadiusM / (SceneryEarthMeanRadiusM + altitude));
    const double atmosphericRangeM =
        altitudeAdjustedAtmosphericVisibilityM(altitude, visibility);
    // The high-altitude path may extend legacy visibility, never reduce it.
    const double targetRange = std::max(legacyRange, std::min(
        horizonM, std::min(atmosphericRangeM, rangeCap)));
    const double blend = std::min(1.0, std::max(0.0,
        (altitude - SceneryHorizonActivationAltitudeM) /
        (SceneryHorizonFullRangeAltitudeM - SceneryHorizonActivationAltitudeM)));
    const double expandedRange = legacyRange + (targetRange - legacyRange) * blend;

    return std::min(std::max(0.0, expandedRange), rangeCap);
}

} // namespace flightgear
