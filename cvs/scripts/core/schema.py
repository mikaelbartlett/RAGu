from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel


class CVContact(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin: Optional[str] = None
    website: Optional[str] = None


class CVLocation(BaseModel):
    city: Optional[str] = None
    country: Optional[str] = None


class CVProfile(BaseModel):
    full_name: Optional[str] = None
    headline: Optional[str] = None
    location: Optional[CVLocation] = None
    contact: Optional[CVContact] = None
    headshot_url: Optional[str] = None


class CVExperienceItem(BaseModel):
    company: Optional[str] = None
    role: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    location: Optional[str] = None
    work_mode: Optional[str] = None
    achievements: Optional[List[str]] = None
    technologies: Optional[List[str]] = None


class CVEducationItem(BaseModel):
    degree: Optional[str] = None
    field: Optional[str] = None
    institution: Optional[str] = None
    graduation_year: Optional[int] = None
    location: Optional[str] = None
    notes: Optional[str] = None


class CVCertificationItem(BaseModel):
    name: Optional[str] = None
    issuer: Optional[str] = None
    year: Optional[int] = None


class CVSkills(BaseModel):
    core: Optional[List[str]] = None
    technical: Optional[List[str]] = None
    tools: Optional[List[str]] = None
    soft: Optional[List[str]] = None
    languages: Optional[List[str]] = None


class CVProjectItem(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    impact: Optional[str] = None
    skills: Optional[List[str]] = None


class CVVolunteerItem(BaseModel):
    organization: Optional[str] = None
    role: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    achievements: Optional[List[str]] = None


class CVPayload(BaseModel):
    profile: Optional[CVProfile] = None
    summary: Optional[str] = None
    experience: Optional[List[CVExperienceItem]] = None
    education: Optional[List[CVEducationItem]] = None
    certifications: Optional[List[CVCertificationItem]] = None
    skills: Optional[CVSkills] = None
    projects: Optional[List[CVProjectItem]] = None
    volunteer: Optional[List[CVVolunteerItem]] = None
    interests: Optional[List[str]] = None
