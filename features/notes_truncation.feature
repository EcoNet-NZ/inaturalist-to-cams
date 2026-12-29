#  ====================================================================
#  Copyright 2026 EcoNet.NZ
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#  ====================================================================

Feature: Processing iNaturalist observations truncates Notes to 3000 characters after HTML sanitisation

	Rule: Notes exceeding 3000 characters are truncated to 3000 characters
		Example: Notes of 3000 characters are not truncated
		Given iNaturalist has a new OMB observation with a description of 3000 characters
		When we process the observation
		Then the visits record 'Notes' has length 3000
		And the visits record 'Notes' does not end with '...'

		Example: Notes longer than 3000 characters are truncated to 3000 characters
		Given iNaturalist has a new OMB observation with a description of 3050 characters
		When we process the observation
		Then the visits record 'Notes' has length 3000
		And the visits record 'Notes' ends with '...'

	Rule: Notes are truncated to 3000 characters after HTML sanitisation has run
		Example: Notes under 3000 characters that expand past 3000 characters after HTML sanitisation are truncated
		Given iNaturalist has a new OMB observation with a description of 2960 characters followed by '<a href="http://a.nz/x=1">x</a>'
		When we process the observation
		Then the visits record 'Notes' has length 3000
		And the visits record 'Notes' ends with '...'
		And the visits record 'Notes' contains '(INVALID URL DETECTED'

		Example: Notes over 3000 characters that shrink under 3000 characters after HTML sanitisation are not truncated
		Given iNaturalist has a new OMB observation with a description of 2900 characters followed by '<a href="https://www.google.co.nz/maps/@-36.870013,174.8628706,3a,21.3y,172.22h,83.33t/data=!3m6!1e1!3m4!1sWNeFx4TNIV6kKLgalvaGuA!2e0!7i13312!8i6656!6m1!1e1">Street View - Nov 2015</a>'
		When we process the observation
		Then the visits record 'Notes' has length 2960
		And the visits record 'Notes' ends with '(INVALID URL DETECTED - see iNaturalist link for full notes)'

		Example: Invalid HTML link straddling the 3000 character limit is sanitised before truncation
		Given iNaturalist has a new OMB observation with a description of 2990 characters followed by '<a href="https://www.otherplace.co.nz/@-aw,wor.d/data=,1!23">Street View - Nov 2015</a>'
		When we process the observation
		Then the visits record 'Notes' has length 3000
		And the visits record 'Notes' ends with '...'
		And the visits record 'Notes' does not contain '<a href='

	Rule: Re-syncing an observation with truncated Notes does not treat Notes as changed
		Example: An observation with truncated Notes is unchanged when verified by another user
		Given iNaturalist has a new OMB observation with a description of 3050 characters
		And that observation has been synced
		And we read the updated observation
		And the OMB observation is verified by another user
		When we process the observation
		Then the updated observation is unchanged
		And the WeedLocations feature has an associated record with 1 child visits record
