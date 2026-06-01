"""
Script to update upcoming_exams.html with checkbox-based material selection
"""

import re

# Read the file
with open(r'c:\Users\My pc\Desktop\SmartExaminer6\templates\upcoming_exams.html', 'r', encoding='utf-8') as f:
    content = f.read()

# Pattern 1: Replace Create Exam modal material selection (lines ~148-156)
old_pattern_1 = r'''            <div class="form-group">
                <label class="form-label">Study Materials \(Optional\)</label>
                <select name="material_ids" class="form-control" multiple size="5">
                    {% for material in all_materials %}
                    <option value="{{ material\.id }}">{{ material\.title }}</option>
                    {% endfor %}
                </select>
                <small class="text-muted">Hold Ctrl/Cmd to select multiple</small>
            </div>'''

new_content_1 = '''            <div class="form-group">
                <label class="form-label">Study Materials (Optional)</label>
                <div style="max-height: 300px; overflow-y: auto; border: 1.5px solid var(--border); border-radius: var(--radius-md); padding: 1rem;">
                    {% if folder_tree %}
                    {% for subject, folders in folder_tree.items() %}
                    <div style="margin-bottom: 1rem;">
                        <div style="font-weight: 600; color: var(--primary); margin-bottom: 0.5rem;">{{ subject }}</div>
                        {% for item in folders %}
                        <details style="margin-left: 0.5rem; margin-bottom: 0.5rem;">
                            <summary style="cursor: pointer; padding: 0.5rem; background: rgba(var(--primary-rgb), 0.05); border-radius: var(--radius-sm); font-weight: 500;">📁 {{ item.folder.name }}</summary>
                            <div style="margin-left: 1rem; margin-top: 0.5rem;">
                                {% for material in item.materials %}
                                <label style="display: flex; align-items: center; padding: 0.5rem; cursor: pointer; border-radius: var(--radius-sm); transition: background 0.2s;" onmouseover="this.style.background='rgba(var(--primary-rgb), 0.05)'" onmouseout="this.style.background=''">
                                    <input type="checkbox" name="material_ids" value="{{ material.id }}" style="margin-right: 0.5rem;">
                                    <span>{% if material.file_type == 'pdf' %}📄{% elif material.file_type == 'docx' %}📝{% elif material.file_type == 'pptx' %}📊{% endif %} {{ material.title }}</span>
                                </label>
                                {% endfor %}
                            </div>
                        </details>
                        {% endfor %}
                    </div>
                    {% endfor %}
                    {% endif %}
                    {% if orphan_materials %}
                    <div style="margin-top: 1rem;">
                        <div style="font-weight: 600; color: var(--text-muted); margin-bottom: 0.5rem;">Uncategorized</div>
                        {% for material in orphan_materials %}
                        <label style="display: flex; align-items: center; padding: 0.5rem; cursor: pointer; border-radius: var(--radius-sm); transition: background 0.2s;" onmouseover="this.style.background='rgba(var(--primary-rgb), 0.05)'" onmouseout="this.style.background=''">
                            <input type="checkbox" name="material_ids" value="{{ material.id }}" style="margin-right: 0.5rem;">
                            <span>{% if material.file_type == 'pdf' %}📄{% elif material.file_type == 'docx' %}📝{% elif material.file_type == 'pptx' %}📊{% endif %} {{ material.title }}</span>
                        </label>
                        {% endfor %}
                    </div>
                    {% endif %}
                    {% if not folder_tree and not orphan_materials %}
                    <div style="text-align: center; padding: 2rem; color: var(--text-muted);">No study materials available</div>
                    {% endif %}
                </div>
                <small class="text-muted">Select multiple materials by checking the boxes</small>
            </div>'''

# Pattern 2: Replace Add Material modal selection (lines ~203-211)
old_pattern_2 = r'''            <div class="form-group">
                <label class="form-label">Select Material</label>
                <select name="material_id" class="form-control" required>
                    <option value="">-- Select Material --</option>
                    {% for material in all_materials %}
                    <option value="{{ material\.id }}">{{ material\.title }}</option>
                    {% endfor %}
                </select>
            </div>'''

new_content_2 = '''            <div class="form-group">
                <label class="form-label">Select Material</label>
                <div style="max-height: 300px; overflow-y: auto; border: 1.5px solid var(--border); border-radius: var(--radius-md); padding: 1rem;">
                    {% if folder_tree %}
                    {% for subject, folders in folder_tree.items() %}
                    <div style="margin-bottom: 1rem;">
                        <div style="font-weight: 600; color: var(--primary); margin-bottom: 0.5rem;">{{ subject }}</div>
                        {% for item in folders %}
                        <details style="margin-left: 0.5rem; margin-bottom: 0.5rem;">
                            <summary style="cursor: pointer; padding: 0.5rem; background: rgba(var(--primary-rgb), 0.05); border-radius: var(--radius-sm); font-weight: 500;">📁 {{ item.folder.name }}</summary>
                            <div style="margin-left: 1rem; margin-top: 0.5rem;">
                                {% for material in item.materials %}
                                <label style="display: flex; align-items: center; padding: 0.5rem; cursor: pointer; border-radius: var(--radius-sm); transition: background 0.2s;" onmouseover="this.style.background='rgba(var(--primary-rgb), 0.05)'" onmouseout="this.style.background=''">
                                    <input type="radio" name="material_id" value="{{ material.id }}" style="margin-right: 0.5rem;" required>
                                    <span>{% if material.file_type == 'pdf' %}📄{% elif material.file_type == 'docx' %}📝{% elif material.file_type == 'pptx' %}📊{% endif %} {{ material.title }}</span>
                                </label>
                                {% endfor %}
                            </div>
                        </details>
                        {% endfor %}
                    </div>
                    {% endfor %}
                    {% endif %}
                    {% if orphan_materials %}
                    <div style="margin-top: 1rem;">
                        <div style="font-weight: 600; color: var(--text-muted); margin-bottom: 0.5rem;">Uncategorized</div>
                        {% for material in orphan_materials %}
                        <label style="display: flex; align-items: center; padding: 0.5rem; cursor: pointer; border-radius: var(--radius-sm); transition: background 0.2s;" onmouseover="this.style.background='rgba(var(--primary-rgb), 0.05)'" onmouseout="this.style.background=''">
                            <input type="radio" name="material_id" value="{{ material.id }}" style="margin-right: 0.5rem;" required>
                            <span>{% if material.file_type == 'pdf' %}📄{% elif material.file_type == 'docx' %}📝{% elif material.file_type == 'pptx' %}📊{% endif %} {{ material.title }}</span>
                        </label>
                        {% endfor %}
                    </div>
                    {% endif %}
                    {% if not folder_tree and not orphan_materials %}
                    <div style="text-align: center; padding: 2rem; color: var(--text-muted);">No study materials available</div>
                    {% endif %}
                </div>
                <small class="text-muted">Select one material to add to this exam</small>
            </div>'''

# Apply replacements using regex
content = re.sub(old_pattern_1, new_content_1, content, flags=re.DOTALL)
content = re.sub(old_pattern_2, new_content_2, content, flags=re.DOTALL)

# Write back
with open(r'c:\Users\My pc\Desktop\SmartExaminer6\templates\upcoming_exams.html', 'w', encoding='utf-8') as f:
    f.write(content)

print("Successfully updated upcoming_exams.html")
print("Changes:")
print("1. Create Exam modal - checkboxes with folders")
print("2. Add Material modal - radio buttons with folders")
