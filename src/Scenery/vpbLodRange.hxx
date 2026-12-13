/*
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Extend only large terrain PagedLOD ranges. Small PagedLOD nodes (for
 * vegetation, buildings and other local objects) retain their authored range.
 */

#pragma once

#include <cmath>
#include <cstddef>

#include <osg/NodeVisitor>
#include <osg/PagedLOD>

namespace flightgear
{

class ExtendTerrainPagedLODVisitor final : public osg::NodeVisitor
{
public:
    ExtendTerrainPagedLODVisitor(float maximumRangeM, float minimumTileRadiusM)
        : osg::NodeVisitor(osg::NodeVisitor::TRAVERSE_ALL_CHILDREN),
          _maximumRangeM(maximumRangeM),
          _minimumTileRadiusM(minimumTileRadiusM)
    {
    }

    void apply(osg::PagedLOD& pagedLod) override
    {
        float radiusM = pagedLod.getRadius();
        if (!std::isfinite(radiusM) || radiusM <= 0.0f)
            radiusM = pagedLod.getBound().radius();
        if (pagedLod.getRangeMode() == osg::LOD::DISTANCE_FROM_EYE_POINT &&
            pagedLod.getNumRanges() > 0 &&
            std::isfinite(radiusM) && radiusM >= _minimumTileRadiusM) {
            const unsigned int farthestRange = pagedLod.getNumRanges() - 1;
            const float minimumM = pagedLod.getMinRange(farthestRange);
            const float maximumM = pagedLod.getMaxRange(farthestRange);
            if (!std::isfinite(maximumM) || _maximumRangeM > maximumM) {
                pagedLod.setRange(farthestRange, minimumM, _maximumRangeM);
                ++_extendedCount;
            }
        }

        // Continue into nested terrain subtiles. The radius threshold prevents
        // small object/vegetation PagedLODs from inheriting the terrain range.
        traverse(pagedLod);
    }

    std::size_t extendedCount() const noexcept
    {
        return _extendedCount;
    }

private:
    float _maximumRangeM;
    float _minimumTileRadiusM;
    std::size_t _extendedCount = 0;
};

inline std::size_t extendTerrainPagedLODRanges(
    osg::Node* root,
    float maximumRangeM,
    float minimumTileRadiusM)
{
    if (!root || !std::isfinite(maximumRangeM) || maximumRangeM <= 0.0f ||
        !std::isfinite(minimumTileRadiusM) || minimumTileRadiusM < 0.0f) {
        return 0;
    }

    ExtendTerrainPagedLODVisitor visitor(maximumRangeM, minimumTileRadiusM);
    root->accept(visitor);
    return visitor.extendedCount();
}

} // namespace flightgear
