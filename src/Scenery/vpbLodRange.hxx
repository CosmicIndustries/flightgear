/*
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Adjust only large terrain PagedLOD ranges. Preserve each authored far range
 * and restore it when the viewer descends. Small object PagedLODs are untouched.
 */

#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>

#include <osg/NodeVisitor>
#include <osg/PagedLOD>

namespace flightgear
{

class UpdateTerrainPagedLODVisitor final : public osg::NodeVisitor
{
public:
    UpdateTerrainPagedLODVisitor(float visibleRangeM, float legacyRangeM, float minimumTileRadiusM)
        : osg::NodeVisitor(osg::NodeVisitor::TRAVERSE_ALL_CHILDREN),
          _visibleRangeM(visibleRangeM),
          _legacyRangeM(legacyRangeM),
          _minimumTileRadiusM(minimumTileRadiusM)
    {
    }

    void apply(osg::PagedLOD& pagedLod) override
    {
        // SimGear uses this explicit name for STG object and random-object
        // paging. Its tile-sized bound must never be mistaken for terrain.
        const bool isObjectLOD =
            pagedLod.getName().compare(0, 14, "pagedObjectLOD") == 0;

        float radiusM = pagedLod.getRadius();
        if (!std::isfinite(radiusM) || radiusM <= 0.0f)
            radiusM = pagedLod.getBound().radius();
        if (!isObjectLOD &&
            pagedLod.getRangeMode() == osg::LOD::DISTANCE_FROM_EYE_POINT &&
            pagedLod.getNumRanges() > 0 &&
            std::isfinite(radiusM) && radiusM >= _minimumTileRadiusM) {
            const unsigned int farthestRange = pagedLod.getNumRanges() - 1;
            const float minimumM = pagedLod.getMinRange(farthestRange);
            const float currentMaximumM = pagedLod.getMaxRange(farthestRange);
            float authoredMaximumM = currentMaximumM;
            if (!pagedLod.getUserValue("flightgear-authored-terrain-far-range-m",
                                       authoredMaximumM)) {
                pagedLod.setUserValue("flightgear-authored-terrain-far-range-m",
                                      currentMaximumM);
            }

            if (std::isfinite(authoredMaximumM)) {
                const float targetMaximumM = _visibleRangeM > _legacyRangeM
                    ? std::max(authoredMaximumM, _visibleRangeM + radiusM)
                    : authoredMaximumM;
                if (std::fabs(currentMaximumM - targetMaximumM) > 0.5f) {
                    pagedLod.setRange(farthestRange, minimumM, targetMaximumM);
                    ++_updatedCount;
                }
            }
        }

        // Continue into nested terrain subtiles. The radius threshold prevents
        // small or explicitly named object/vegetation PagedLODs from inheriting the terrain range.
        traverse(pagedLod);
    }

    std::size_t updatedCount() const noexcept
    {
        return _updatedCount;
    }

private:
    float _visibleRangeM;
    float _legacyRangeM;
    float _minimumTileRadiusM;
    std::size_t _updatedCount = 0;
};

inline std::size_t updateTerrainPagedLODRanges(
    osg::Node* root,
    float visibleRangeM,
    float legacyRangeM,
    float minimumTileRadiusM)
{
    if (!root || !std::isfinite(visibleRangeM) || visibleRangeM < 0.0f ||
        !std::isfinite(legacyRangeM) || legacyRangeM < 0.0f ||
        !std::isfinite(minimumTileRadiusM) || minimumTileRadiusM < 0.0f) {
        return 0;
    }

    UpdateTerrainPagedLODVisitor visitor(visibleRangeM, legacyRangeM, minimumTileRadiusM);
    root->accept(visitor);
    return visitor.updatedCount();
}

} // namespace flightgear
